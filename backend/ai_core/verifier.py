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
        import traceback
        traceback.print_exc()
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


def verify_claims(raw_input: str, max_claims: int = 3) -> list[VerificationOutput]:
    """
    Extracts up to `max_claims` check-worthy atomic claims via `extract_claims_and_entities`,
    verifies each `.atomic_claim` through `verify_claim()`, and restores each claim's
    verbatim `original_sentence` on `output.claim` for accurate input text mapping.
    """
    cleaned_input = (raw_input or "").strip()
    if not cleaned_input:
        return [verify_claim("")]

    try:
        from .nlp_extractor import extract_claims_and_entities

        extracted = extract_claims_and_entities(cleaned_input, max_claims=max_claims)
        raw_claims = getattr(extracted, "claims", None) or []
    except Exception as exc:
        print(f"[AI Core] Multi-claim extraction failed for '{cleaned_input[:80]}': {exc}")
        return [verify_claim(cleaned_input)]

    claim_tuples: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for item in raw_claims:
        if hasattr(item, "check_worthy") and not item.check_worthy:
            continue
        if isinstance(item, str):
            atomic_text = item.strip()
            orig_text = item.strip()
            src_text = item.strip()
        else:
            atomic_text = str(
                getattr(item, "atomic_claim", None)
                or getattr(item, "claim", None)
                or ""
            ).strip()
            orig_text = str(
                getattr(item, "original_sentence", None)
                or atomic_text
            ).strip()
            src_text = str(
                getattr(item, "source_text", None)
                or orig_text
                or atomic_text
            ).strip()

        normalized = atomic_text.lower()
        if atomic_text and normalized not in seen:
            seen.add(normalized)
            claim_tuples.append((atomic_text, orig_text, src_text))
        if len(claim_tuples) >= max_claims:
            break

    if not claim_tuples:
        return [verify_claim(cleaned_input)]

    results: list[VerificationOutput] = []
    for atomic_claim, orig_sentence, src_text in claim_tuples:
        try:
            output = verify_claim(atomic_claim)
            output.claim = atomic_claim or orig_sentence
            output.source_text = src_text or orig_sentence
            results.append(output)
        except Exception as exc:
            print(f"[AI Core] Failed verifying claim '{atomic_claim[:60]}': {exc}")

    return results if results else [verify_claim(cleaned_input)]