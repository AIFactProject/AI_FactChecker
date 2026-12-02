from nlp_extractor import extract_claims_and_entities
from mock_retriever import mock_retrieve_evidence

SAMPLE_MESSY_ARTICLE = """
I honestly think modern healthcare is way too expensive and doctors never listen to patients anymore!
Last week, a viral wellness post claimed that taking 4,000 IU/day of Vitamin D completely prevents
COVID-19 infection in elderly adults and also cures chronic insomnia within 48 hours.
Meanwhile, many people on social media believe that drinking raw unpasteurized milk cures lactose
intolerance in children. Everyone should really do their own research before trusting big pharma.
"""


def run_step2_test():
    print("--- Running Step 2: NLP Claim Decomposition & Entity Extraction ---\n")
    extraction = extract_claims_and_entities(SAMPLE_MESSY_ARTICLE)

    print(f"Total sentences scanned: {extraction.total_sentences_analyzed}")
    print(f"Verifiable atomic claims extracted: {len(extraction.claims)}\n")

    for idx, item in enumerate(extraction.claims, start=1):
        search_entities = item.entities.to_search_list()
        print(f"Claim #{idx}: {item.atomic_claim}")
        print(f"  Diseases:    {item.entities.diseases}")
        print(f"  Drugs/Chem:  {item.entities.drugs_or_chemicals}")
        print(f"  Dosages:     {item.entities.dosages}")
        print(f"  Populations: {item.entities.populations}")

        # Hand off directly to Person 1's retriever interface (mocked for now)
        chunks = mock_retrieve_evidence(
            claim=item.atomic_claim,
            entities=search_entities,
            top_k=2,
        )
        print(f"  -> Retriever returned {len(chunks)} chunks (Top ID: {chunks[0].chunk_id})\n")


if __name__ == "__main__":
    run_step2_test()