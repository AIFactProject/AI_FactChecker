from mock_retriever import mock_retrieve_evidence
from reranker import EvidenceReranker


def run_step3_test():
    reranker = EvidenceReranker()

    # --- TEST 1: Relevant Claim (Should keep COVID-19 Vitamin D chunks & drop noise) ---
    claim_1 = "High-dose Vitamin D prevents COVID-19 infection."
    candidates_1 = mock_retrieve_evidence(claim=claim_1, entities=["Vitamin D", "COVID-19"], top_k=25)

    result_1 = reranker.rerank(claim=claim_1, chunks=candidates_1, top_k=5, threshold=0.45)

    print("\n================ TEST 1: RELEVANT CLAIM ================")
    print(f"Claim: {result_1.claim}")
    print(f"Candidates In: {result_1.total_candidates} -> Gold Chunks Kept: {len(result_1.reranked_chunks)}")
    print(f"Top Score: {result_1.top_score} | Needs Query Rewrite? {result_1.needs_query_rewrite}\n")

    for rank, chunk in enumerate(result_1.reranked_chunks, start=1):
        print(
            f"  #{rank} [{chunk.chunk_id}] "
            f"Rerank Score: {chunk.rerank_score:.4f} (Old Hybrid: {chunk.hybrid_score:.2f}) | {chunk.study_type}"
        )

    # --- TEST 2: Unrelated Claim (Should trigger Corrective RAG Query Rewrite) ---
    claim_2 = "Drinking green tea reverses Type 1 diabetes in teenagers."
    candidates_2 = mock_retrieve_evidence(claim=claim_2, entities=["green tea", "Type 1 diabetes"], top_k=25)

    result_2 = reranker.rerank(claim=claim_2, chunks=candidates_2, top_k=5, threshold=0.45)

    print("\n================ TEST 2: UNMATCHED CLAIM ================")
    print(f"Claim: {result_2.claim}")
    print(f"Candidates In: {result_2.total_candidates} -> Gold Chunks Kept: {len(result_2.reranked_chunks)}")
    print(f"Top Score: {result_2.top_score} | Needs Query Rewrite? {result_2.needs_query_rewrite}")


if __name__ == "__main__":
    run_step3_test()