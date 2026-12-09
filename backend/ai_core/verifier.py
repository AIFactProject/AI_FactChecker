from .agent_graph import crag_app
from .schemas import VerificationOutput


def verify_claim(raw_input: str) -> VerificationOutput:
    """
    Main entry point called by Person 3's FastAPI endpoint.
    Accepts raw text or a news URL and returns a validated VerificationOutput object.
    """
    cleaned_input = (raw_input or "").strip()
    if not cleaned_input:
        return VerificationOutput(
            claim="",
            verdict="INCONCLUSIVE",
            confidence_score=0.0,
            nli_probabilities={"SUPPORTS": 0.0, "REFUTES": 0.0, "NOT_ENOUGH_INFO": 1.0},
            general_summary="Please enter a factual claim or article URL to verify.",
            clinical_explanation="Empty input received by AI Core.",
            citations=[],
        )

    initial_state = {
        "raw_input": cleaned_input,
        "claims": [],
        "entities": [],
        "retrieved_chunks": [],
        "reranked_chunks": [],
        "rewrite_count": 0,
        "nli_scores": {},
        "final_output": None,
        "active_claim": "",
        "search_query": "",
        "top_rerank_score": 0.0,
        "use_web_fallback": False,
    }

    try:
        final_state = crag_app.invoke(initial_state)
        output = final_state.get("final_output")
        if output is None:
            raise RuntimeError("CRAG graph completed without producing final_output.")
        return output
    except Exception as exc:
        print(f"[AI Core Error] Pipeline failed for input '{cleaned_input[:80]}': {exc}")
        return VerificationOutput(
            claim=cleaned_input,
            verdict="INCONCLUSIVE",
            confidence_score=0.0,
            nli_probabilities={"SUPPORTS": 0.0, "REFUTES": 0.0, "NOT_ENOUGH_INFO": 1.0},
            general_summary=(
                "The verification service encountered a temporary error while checking this claim. "
                "Please try again shortly."
            ),
            clinical_explanation=f"Upstream AI Core pipeline error: {type(exc).__name__}",
            citations=[],
        )