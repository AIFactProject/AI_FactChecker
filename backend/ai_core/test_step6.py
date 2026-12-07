from schemas import Citation, VerificationOutput
from mock_retriever import mock_retrieve_evidence
from citation_verifier import verify_citations


def run_citation_test():
    chunks = mock_retrieve_evidence(
        claim="High-dose Vitamin D prevents COVID-19 infection.",
        entities=["Vitamin D", "COVID-19"],
        top_k=5,
    )

    # Simulate an LLM output with 1 real citation, 1 fabricated tag, and 1 ungrounded sentence
    dirty_output = VerificationOutput(
        claim="High-dose Vitamin D prevents COVID-19 infection.",
        verdict="REFUTED",
        confidence_score=0.89,
        nli_probabilities={"SUPPORTS": 0.03, "REFUTES": 0.89, "NOT_ENOUGH_INFO": 0.08},
        general_summary="Clinical trials found that Vitamin D supplementation did not reduce COVID-19 infection risk.",
        clinical_explanation=(
            "In the CORONAVIT randomized controlled trial of 6,200 UK adults, vitamin D supplementation "
            "was not associated with a reduction in swab-test-confirmed COVID-19 [pmid_36070894_c1]. "
            "An invented miracle study also claimed sunlight cures every virus overnight [pmid_99999999_FAKE]. "
            "Astronauts on Mars routinely consume citrus juice for bone density [who_nih_vitd_g1]."
        ),
        citations=[
            Citation(
                chunk_id="pmid_36070894_c1",
                source_org="Wrong Org Name",
                url="https://wrong-url.example.com",
                quoted_passage="not associated with a reduction in the risk of all-cause acute respiratory tract infection",
            ),
            Citation(
                chunk_id="pmid_99999999_FAKE",
                source_org="Fake Journal",
                url="https://fake.example.com",
                quoted_passage="invented quote",
            ),
        ],
    )

    cleaned = verify_citations(dirty_output, reranked_chunks=chunks, min_overlap=0.20)

    print("=== CLEANED CLINICAL EXPLANATION ===")
    print(cleaned.clinical_explanation)
    print("\n=== VERIFIED CITATIONS ===")
    for c in cleaned.citations:
        print(f"  - {c.chunk_id} | {c.source_org} | {c.url}")
    print("\n=== CITATION AUDIT SUMMARY ===")
    print(cleaned.citation_audit.model_dump_json(indent=2))


if __name__ == "__main__":
    run_citation_test()