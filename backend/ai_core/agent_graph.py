import os
from typing import Dict, List, Literal, Optional, TypedDict
from dotenv import load_dotenv
from google import genai
from google.genai import types
import time
from google.genai import errors as genai_errors
from pydantic import BaseModel, Field
from .citation_verifier import verify_citations
from .schemas import Citation, EvidenceChunk, VerificationOutput
from .mock_retriever import mock_retrieve_evidence
from .nlp_extractor import extract_claims_and_entities
from .reranker import EvidenceReranker
from .stance_classifier import predict_stance

from pathlib import Path
from dotenv import load_dotenv


USE_MOCK_RETRIEVER = os.getenv("USE_MOCK_RETRIEVER", "true").lower() == "true"


def call_retriever(claim: str, entities: List[str], top_k: int = 25, use_web_fallback: bool = False):
    """
    Central retriever bridge.
    Set USE_MOCK_RETRIEVER=false once Person 1 merges Part 1 into the monorepo.
    """
    if USE_MOCK_RETRIEVER:
        return mock_retrieve_evidence(
            claim=claim,
            entities=entities,
            top_k=top_k,
            use_web_fallback=use_web_fallback,
        )

    # Person 1 hookup (update this import path once Person 1 merges their branch)
    from retrieval.retriever import retrieve_evidence
    return retrieve_evidence(
        claim=claim,
        entities=entities,
        top_k=top_k,
        use_web_fallback=use_web_fallback,
    )


# Loads backend/ai_core/.env locally; on Render, OS env vars take precedence automatically
load_dotenv(Path(__file__).resolve().parent / ".env")

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
FALLBACK_GEMINI_MODEL = os.getenv("FALLBACK_GEMINI_MODEL", "gemini-3.6-flash")


def call_gemini_with_retry(contents, response_schema, temperature=0.0, max_retries=3):
    """Calls Gemini with backoff retries and switches to a fallback model on 503/429 spikes."""
    models_to_try = [GEMINI_MODEL]
    if FALLBACK_GEMINI_MODEL and FALLBACK_GEMINI_MODEL != GEMINI_MODEL:
        models_to_try.append(FALLBACK_GEMINI_MODEL)

    last_error = None
    for model_name in models_to_try:
        for attempt in range(1, max_retries + 1):
            try:
                return client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=response_schema,
                        temperature=temperature,
                    ),
                )
            except genai_errors.APIError as e:
                last_error = e
                status_code = getattr(e, "code", None)
                if status_code in (429, 500, 503):
                    wait_seconds = 2 * attempt
                    print(
                        f"  [Gemini API] {model_name} returned {status_code}. "
                        f"Retrying in {wait_seconds}s (attempt {attempt}/{max_retries})..."
                    )
                    time.sleep(wait_seconds)
                else:
                    raise
        print(f"  [Gemini API] Switching to fallback model after retries failed on {model_name}...")

    raise last_error

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# Initialize reranker once so it is reused across requests
reranker = EvidenceReranker()

# Thresholds for the Corrective RAG loop
RERANK_THRESHOLD = 0.45
MAX_REWRITES = 2


# ---------------------------------------------------------
# 1. Define GraphState(TypedDict)
# ---------------------------------------------------------
class GraphState(TypedDict):
    raw_input: str
    claims: List[str]
    entities: List[str]
    retrieved_chunks: List[EvidenceChunk]
    reranked_chunks: List[EvidenceChunk]
    rewrite_count: int
    nli_scores: Dict[str, float]
    final_output: Optional[VerificationOutput]
    # Internal helper fields for the CRAG loop
    active_claim: str
    search_query: str
    top_rerank_score: float
    use_web_fallback: bool


class RewrittenQuery(BaseModel):
    """Structured output for the CRAG query rewriter node."""
    rewritten_query: str = Field(
        ...,
        description="Search query rewritten into precise domain/clinical MeSH keywords.",
    )
    reasoning: str = Field(
        ...,
        description="Short explanation of how layperson terms were translated into technical search terms.",
    )


class LLMVerdictDraft(BaseModel):
    """Gemini-compatible schema containing only the fields the LLM needs to write."""
    verdict: Literal["SUPPORTED", "REFUTED", "MISLEADING", "INCONCLUSIVE"] = Field(
        ..., description="Final categorical assessment grounded in retrieved evidence."
    )
    general_summary: str = Field(
        ..., description="Plain-language explanation tailored for everyday users."
    )
    clinical_explanation: str = Field(
        ..., description="Detailed technical synthesis with exact inline [chunk_id] citations."
    )
    citations: List[Citation] = Field(
        default_factory=list, description="List of verified source citations backing the explanations."
    )


# ---------------------------------------------------------
# 2. Define Graph Nodes
# ---------------------------------------------------------
def extract_node(state: GraphState):
    """Node 1: Decomposes raw text/URL into atomic claims and entities (Step 2)."""
    print("\n[Node 1: extract_node] Extracting verifiable claims and entities...")
    extraction = extract_claims_and_entities(state["raw_input"], max_claims=5)

    if not extraction.claims:
        return {
            "claims": [],
            "entities": [],
            "active_claim": "",
            "search_query": "",
            "final_output": VerificationOutput(
                claim=state["raw_input"],
                verdict="INCONCLUSIVE",
                confidence_score=0.0,
                nli_probabilities={"SUPPORTS": 0.0, "REFUTES": 0.0, "NOT_ENOUGH_INFO": 1.0},
                general_summary="No verifiable factual claims were detected in the submitted text.",
                clinical_explanation="Input text contained opinions, questions, or non-verifiable statements.",
                citations=[],
            ),
        }

    # Select the primary atomic claim for this graph run (verifier.py can loop over all claims)
    primary = extraction.claims[0]
    all_claims = [c.atomic_claim for c in extraction.claims]
    search_entities = primary.entities.to_search_list()

    print(f"  Primary Atomic Claim: {primary.atomic_claim}")
    print(f"  Extracted Entities:   {search_entities}")

    return {
        "claims": all_claims,
        "entities": search_entities,
        "active_claim": primary.atomic_claim,
        "search_query": primary.atomic_claim,
        "rewrite_count": 0,
        "use_web_fallback": False,
    }


def retrieve_node(state: GraphState):
    """Node 2: Calls Person 1's hybrid retriever (and live web/PubMed fallback on retry)."""
    attempt = state.get("rewrite_count", 0) + 1
    print(f"\n[Node 2: retrieve_node] Attempt #{attempt} | Fallback={state['use_web_fallback']}")

    chunks = call_retriever(
        claim=state["search_query"],
        entities=state["entities"],
        top_k=25,
        use_web_fallback=state["use_web_fallback"],
    )
    return {"retrieved_chunks": chunks}


def rerank_node(state: GraphState):
    """Node 3: Runs Cross-Encoder reranking to filter top 25 chunks down to top 5 (Step 3)."""
    print("\n[Node 3: rerank_node] Reranking retrieved chunks...")
    rerank_result = reranker.rerank(
        claim=state["active_claim"],
        chunks=state["retrieved_chunks"],
        top_k=5,
        threshold=RERANK_THRESHOLD,
    )

    print(
        f"  Top Rerank Score: {rerank_result.top_score:.4f} | "
        f"Gold Chunks Kept: {len(rerank_result.reranked_chunks)}"
    )

    return {
        "reranked_chunks": rerank_result.reranked_chunks,
        "top_rerank_score": rerank_result.top_score,
    }


def rewrite_query_node(state: GraphState):
    """
    Node 4 (Corrective RAG): Triggered when max(rerank_score) < 0.45 and rewrite_count < 2.
    Converts layperson phrasing into precise clinical/MeSH or formal domain search terms
    and enables Person 1's live web/PubMed fallback for the next retrieval attempt.
    """
    new_count = state["rewrite_count"] + 1
    print(
        f"\n[Node 4: rewrite_query_node] Low relevance ({state['top_rerank_score']:.4f} < {RERANK_THRESHOLD}). "
        f"Rewriting query (Retry {new_count}/{MAX_REWRITES})..."
    )

    prompt = f"""
You are a search query optimization specialist for an academic and evidence-based fact-checking system.
The previous search query failed to retrieve relevant evidence chunks.

Original claim: {state["active_claim"]}
Previous search query: {state["search_query"]}
Extracted entities: {state["entities"]}
Retry attempt: {new_count} of {MAX_REWRITES}

Rewrite the query into concise, authoritative search keywords:
- For medical/health claims, translate layperson phrasing into formal clinical and MeSH terminology
  (example: "heart attack from energy drinks" becomes "caffeine taurine acute myocardial infarction arrhythmia").
- For other domains, translate slang or casual phrasing into formal research, policy, or scientific terminology.
- Remove filler words and focus on core interventions, outcomes, and technical terms.
"""

    response = call_gemini_with_retry(
        contents=prompt,
        response_schema=RewrittenQuery,
        temperature=0.2,
    )

    rewritten = RewrittenQuery.model_validate_json(response.text)
    print(f"  Rewritten Query: {rewritten.rewritten_query}")
    print(f"  Reason:          {rewritten.reasoning}")

    return {
        "search_query": rewritten.rewritten_query,
        "rewrite_count": new_count,
        "use_web_fallback": True,
    }


def nli_stance_node(state: GraphState):
    """Node 5: Runs fine-tuned DeBERTa NLI Stance Classifier on Top 5 chunks (Step 4)."""
    print("\n[Node 5: nli_stance_node] Predicting NLI stance probabilities...")
    top_chunks = state["reranked_chunks"]

    if not top_chunks:
        print("  No relevant chunks passed threshold after retries. Setting NOT_ENOUGH_INFO.")
        return {
            "nli_scores": {"SUPPORTS": 0.0, "REFUTES": 0.0, "NOT_ENOUGH_INFO": 1.0}
        }

    probs = predict_stance(claim=state["active_claim"], top_5_chunks=top_chunks)
    print(f"  NLI Probabilities: {probs}")
    return {"nli_scores": probs}


def generate_verdict_node(state: GraphState):
    """Node 6: Synthesizes dual explanations with strict [chunk_id] citations via LLM."""
    print("\n[Node 6: generate_verdict_node] Generating grounded verdict and explanations...")
    claim = state["active_claim"]
    chunks = state["reranked_chunks"]
    nli_scores = state["nli_scores"]

    # Guardrail: Never allow the LLM to invent facts if retrieval returned zero valid chunks
    if not chunks:
        return {
            "final_output": VerificationOutput(
                claim=claim,
                verdict="INCONCLUSIVE",
                confidence_score=nli_scores.get("NOT_ENOUGH_INFO", 1.0),
                nli_probabilities=nli_scores,
                general_summary=(
                    "There is currently not enough authoritative evidence in our verified sources "
                    "to confirm or refute this claim."
                ),
                clinical_explanation=(
                    f"After {state['rewrite_count']} query rewrite(s) and live fallback retrieval, "
                    f"no candidate passages exceeded the relevance threshold ({RERANK_THRESHOLD}). "
                    "In accordance with strict grounding guardrails, no verdict was inferred from LLM memory."
                ),
                citations=[],
            )
        }

    # Format retrieved gold chunks with explicit metadata and chunk_id tags
    formatted_evidence = []
    valid_chunk_map = {}
    for c in chunks:
        valid_chunk_map[c.chunk_id] = c
        formatted_evidence.append(
            f"[chunk_id: {c.chunk_id}]\n"
            f"Source: {c.source_org} | Date: {c.pub_date} | Type: {c.study_type} | URL: {c.url}\n"
            f"Passage: {c.text}"
        )
    evidence_block = "\n\n".join(formatted_evidence)

    # Determine calibrated confidence from the winning NLI class
    top_nli_label = max(nli_scores, key=nli_scores.get)
    calibrated_confidence = round(float(nli_scores[top_nli_label]), 4)

    prompt = f"""
You are a rigorous, evidence-grounded Fact Verification Synthesizer.

CLAIM TO VERIFY:
"{claim}"

SUPERVISED ML NLI STANCE PROBABILITIES (from fine-tuned DeBERTa model):
- SUPPORTS: {nli_scores.get("SUPPORTS", 0.0)}
- REFUTES: {nli_scores.get("REFUTES", 0.0)}
- NOT_ENOUGH_INFO: {nli_scores.get("NOT_ENOUGH_INFO", 0.0)}

RETRIEVED VERIFIED EVIDENCE CHUNKS (Top {len(chunks)}):
{evidence_block}

STRICT INSTRUCTIONS:
1. Base your assessment EXCLUSIVELY on the evidence chunks provided above. Do NOT introduce outside facts.
2. Choose verdict from: "SUPPORTED", "REFUTED", "MISLEADING", or "INCONCLUSIVE".
   - Use the NLI probabilities and evidence content together. Use "MISLEADING" if the evidence partially relates to the topic but contradicts exaggerated or causal parts of the claim.
3. Write `general_summary`: 2 to 3 clear, plain-language sentences for everyday citizens with no jargon. Only state facts explicitly present in the provided passage(s). Do NOT mention study designs, sample sizes, limitations, or general background advice unless those exact details appear in the retrieved text.
4. Write `clinical_explanation`: A detailed technical synthesis for researchers and journalists covering study designs, sample sizes, nuances, and limitations. Every factual statement MUST include an exact inline citation tag matching the provided IDs, such as [pmid_36070894_c1]. Only state facts explicitly present in the provided passage(s). Do NOT mention study designs, sample sizes, limitations, or general background advice unless those exact details appear in the retrieved text.
5. Populate `citations`: Include only chunks you actually cited. Copy `chunk_id`, `source_org`, and `url` verbatim from the chunks above, and include a short exact `quoted_passage` from that chunk.
"""

    response = call_gemini_with_retry(
        contents=prompt,
        response_schema=LLMVerdictDraft,
        temperature=0.0,
    )

    draft = LLMVerdictDraft.model_validate_json(response.text)

    # Assemble the full VerificationOutput contract using Step 4's calibrated ML scores
    output = VerificationOutput(
        claim=claim,
        verdict=draft.verdict,
        confidence_score=calibrated_confidence,
        nli_probabilities=nli_scores,
        general_summary=draft.general_summary,
        clinical_explanation=draft.clinical_explanation,
        citations=draft.citations,
    )

    # Step 6 Deterministic Citation Guardrail
    output = verify_citations(output=output, reranked_chunks=chunks, min_overlap=0.20)
    print(
        f"  Citation Audit | Precision: {output.citation_audit.citation_precision:.2f} | "
        f"Avg Overlap: {output.citation_audit.avg_sentence_overlap:.2f} | "
        f"Hallucinated Stripped: {len(output.citation_audit.hallucinated_tags)}"
    )

    return {"final_output": output}


# ---------------------------------------------------------
# 3. Pure-Python Corrective RAG State Machine (No DLLs)
# ---------------------------------------------------------
class CRAGStateMachine:
    """
    Lightweight pure-Python state machine that mirrors LangGraph's
    StateGraph.invoke(initial_state) interface with zero compiled DLL dependencies.
    """

    def invoke(self, initial_state: GraphState):
        state = dict(initial_state)

        # Node 1: Extract atomic claims and entities
        state.update(extract_node(state))
        if not state.get("active_claim"):
            return state

        # Nodes 2 -> 3 -> Conditional Node 4 (Corrective RAG Loop)
        while True:
            state.update(retrieve_node(state))
            state.update(rerank_node(state))

            top_score = state.get("top_rerank_score", 0.0)
            rewrite_count = state.get("rewrite_count", 0)

            if top_score < RERANK_THRESHOLD and rewrite_count < MAX_REWRITES:
                state.update(rewrite_query_node(state))
            else:
                break

        # Node 5: Supervised ML NLI Stance Classifier
        state.update(nli_stance_node(state))

        # Node 6: Grounded LLM Verdict & Citation Synthesizer
        state.update(generate_verdict_node(state))

        return state


# Instantiate once at module import (keeps the exact same name for verifier.py)
crag_app = CRAGStateMachine()