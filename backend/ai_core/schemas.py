from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field

#step2
class BiomedicalEntities(BaseModel):
    """Structured entities extracted from a factual claim for Person 1's retriever."""
    diseases: List[str] = Field(
        default_factory=list,
        description="Diseases, symptoms, or medical conditions (e.g., 'COVID-19', 'lactose intolerance', 'hypertension').",
    )
    drugs_or_chemicals: List[str] = Field(
        default_factory=list,
        description="Drugs, supplements, foods, or biological interventions (e.g., 'Vitamin D', 'raw milk', 'garlic extract').",
    )
    dosages: List[str] = Field(
        default_factory=list,
        description="Specific doses, quantities, or durations (e.g., '4,000 IU/day', '1,000 mg', '48 hours').",
    )
    populations: List[str] = Field(
        default_factory=list,
        description="Target demographic or patient group (e.g., 'elderly adults', 'pregnant women', 'children').",
    )

    def to_search_list(self) -> List[str]:
        """Flattens all extracted entities into a single list for Person 1's retriever."""
        return list(dict.fromkeys(self.diseases + self.drugs_or_chemicals + self.dosages + self.populations))


class AtomicClaim(BaseModel):
    """A single, standalone, verifiable factual claim decomposed from an article."""
    original_sentence: str = Field(..., description="The exact source sentence from the article.")
    source_text: str = Field(
        default="",
        description="Exact substring copied verbatim from the source sentence without rephrasing (used for highlighting).",
    )
    atomic_claim: str = Field(
        ...,
        description="A self-contained factual assertion with all pronouns (it/they/this) resolved.",
    )
    check_worthy: bool = Field(
        ..., description="True if the claim makes a verifiable factual assertion; False if it is pure opinion."
    )
    entities: BiomedicalEntities = Field(..., description="Structured medical/domain entities in this claim.")


class ClaimExtractionResult(BaseModel):
    """Output of Step 2: all check-worthy atomic claims extracted from the user's input."""
    total_sentences_analyzed: int = Field(..., description="Total sentences processed from the input text.")
    claims: List[AtomicClaim] = Field(
        default_factory=list,
        description="List of verifiable, check-worthy atomic claims (opinions and fluff excluded).",
    )

    
#step1
class EvidenceChunk(BaseModel):
    """Contract 1: What Person 1 (Data & Retrieval) hands to Person 2 (AI Core)."""
    chunk_id: str = Field(..., description="Unique identifier for the text chunk (e.g., pmid_36070894_c1).")
    text: str = Field(..., description="The actual passage of evidence retrieved from the source.")
    source_org: str = Field(..., description="Publishing organization or database (e.g., PubMed, WHO, BMJ, JAMA).")
    url: str = Field(..., description="Direct link to the original study or guideline.")
    pub_date: str = Field(..., description="Publication date in YYYY-MM or YYYY-MM-DD format.")
    study_type: str = Field(..., description="Evidence tier (e.g., RCT, Meta-Analysis, Public Guideline, Observational).")
    hybrid_score: float = Field(..., ge=0.0, le=1.0, description="Combined Dense + BM25 retrieval score (0.0 to 1.0).")
    #step3
    rerank_score: Optional[float] = Field(
        default=None, ge=0.0, le=1.0, description="Cross-Encoder relevance probability (0.0 to 1.0) added by Person 2."
    )
    authors: Optional[str] = None
    title: Optional[str] = None


#step3
class RerankResult(BaseModel):
    """Output of Step 3: Top gold chunks filtered by the Cross-Encoder."""
    claim: str = Field(..., description="The claim being evaluated.")
    total_candidates: int = Field(..., description="Number of chunks received from Person 1's retriever.")
    top_score: float = Field(..., ge=0.0, le=1.0, description="Highest Cross-Encoder score among all candidates.")
    needs_query_rewrite: bool = Field(
        ..., description="True if no chunks passed the relevance threshold (triggers Step 5 CRAG loop)."
    )
    reranked_chunks: List[EvidenceChunk] = Field(
        default_factory=list, description="Top-K chunks that passed the threshold, sorted highest to lowest."
    )


#step1
class Citation(BaseModel):
    """Structured reference linking a claim explanation back to an exact EvidenceChunk."""
    chunk_id: str = Field(..., description="Must match a chunk_id from the retrieved EvidenceChunk list.")
    source_org: str = Field(..., description="Organization that published the cited evidence.")
    url: str = Field(..., description="Direct URL for the user to inspect the source.")
    quoted_passage: str = Field(..., description="Short, exact supporting quote from the chunk.")
    authors: Optional[str] = None
    title: Optional[str] = None


#step6
class CitationAudit(BaseModel):
    """Deterministic post-processing audit of inline citations and sentence grounding."""
    total_inline_tags: int = Field(..., description="Total [chunk_id] tags found in the explanation text.")
    valid_inline_tags: int = Field(..., description="Number of tags matching a real Top-5 reranked chunk_id.")
    hallucinated_tags: List[str] = Field(
        default_factory=list,
        description="Any [chunk_id] tags invented by the LLM that were stripped from the output.",
    )
    citation_precision: float = Field(
        ..., ge=0.0, le=1.0, description="Ratio of valid inline tags to total inline tags."
    )
    avg_sentence_overlap: float = Field(
        ..., ge=0.0, le=1.0, description="Average content-word and bigram overlap between cited sentences and their chunks."
    )
    flagged_sentences: List[str] = Field(
        default_factory=list,
        description="Cited sentences whose lexical overlap with their referenced chunk fell below threshold.",
    )


#step1
class VerificationOutput(BaseModel):
    """Contract 2: What Person 2 (AI Core) hands to Person 3 (FastAPI / React UI)."""
    claim: str = Field(..., description="The atomic factual claim that was verified.")
    source_text: Optional[str] = Field(
        default=None,
        description="Exact verbatim substring from the input text for UI highlighting.",
    )
    verdict: Literal["SUPPORTED", "REFUTED", "MISLEADING", "INCONCLUSIVE"] = Field(
        ..., description="Final categorical assessment grounded in retrieved evidence."
    )
    confidence_score: float = Field(
        ..., ge=0.0, le=1.0, description="Calibrated confidence score (0.0 to 1.0) derived from NLI and reranking."
    )
    nli_probabilities: Dict[str, float] = Field(
        ..., description="Softmax probability breakdown: {'SUPPORTS': float, 'REFUTES': float, 'NOT_ENOUGH_INFO': float}."
    )
    general_summary: str = Field(
        ..., description="Plain-language explanation tailored for everyday users."
    )
    clinical_explanation: str = Field(
        ..., description="Detailed technical synthesis (methodology, sample sizes, nuances) for researchers and journalists."
    )
    citations: List[Citation] = Field(
        default_factory=list, description="List of verified source citations backing the explanations."
    )
    citation_audit: Optional[CitationAudit] = Field(
        default=None,
        description="Deterministic citation verification metrics produced in Step 6.",
    )


