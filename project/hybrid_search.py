import os
import chromadb
import pandas as pd
from rank_bm25 import BM25Okapi
import requests

# --- Configuration ---
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CHROMA_DIR = os.path.join(CURRENT_DIR, "chroma_db")

client = chromadb.PersistentClient(path=CHROMA_DIR)
collection = client.get_collection("pubmed_evidence")

# ==========================================
# 1. Initialize Sparse Search (BM25)
# ==========================================
print("Initializing Sparse Search (BM25) from ChromaDB...")
all_data = collection.get()
corpus_texts = all_data['documents']
corpus_metadatas = all_data['metadatas']
corpus_ids = all_data['ids']

# Tokenize text for BM25 (simple lowercase word splitting)
tokenized_corpus = [doc.lower().split(" ") for doc in corpus_texts]
bm25 = BM25Okapi(tokenized_corpus)
print(f"✅ BM25 Index built with {len(corpus_texts)} chunks.")

# ==========================================
# 2. Realtime Fallback (Mock/Simulated)
# ==========================================
def realtime_fallback(query, top_k=25):
    """
    Simulates querying a real-time external API when local knowledge is insufficient.
    In a real medical app, this could be a live PubMed API call or an external LLM.
    """
    print(f"⚠️ Triggering Realtime Fallback for query: '{query}'")
    # Mocking a fallback response
    return [{
        "id": "fallback_001",
        "text": f"Realtime data fetched for '{query}': Please consult a general practitioner for immediate medical advice.",
        "metadata": {"source": "Realtime Web Search", "title": "General Medical Advice"}
    }]

# ==========================================
# 3. Reciprocal Rank Fusion (RRF)
# ==========================================
def reciprocal_rank_fusion(dense_results, sparse_results, k=60):
    """
    Combines rankings from Dense and Sparse searches using RRF algorithm.
    RRF Score = 1 / (k + rank)
    """
    rrf_scores = {}
    
    # Calculate RRF for Dense Results
    for rank, item_id in enumerate(dense_results['ids'][0]):
        if item_id not in rrf_scores:
            rrf_scores[item_id] = 0.0
        rrf_scores[item_id] += 1.0 / (k + (rank + 1))

    # Calculate RRF for Sparse Results
    for rank, item_id in enumerate(sparse_results['ids']):
        if item_id not in rrf_scores:
            rrf_scores[item_id] = 0.0
        rrf_scores[item_id] += 1.0 / (k + (rank + 1))

    # Sort by RRF score descending
    sorted_ids = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
    return sorted_ids

# ==========================================
# 4. Main Hybrid Retrieval Function
# ==========================================
def hybrid_retrieve(query, top_n=25):
    # A. Dense Search (ChromaDB)
    dense_res = collection.query(
        query_texts=[query], 
        n_results=top_n
    )
    
    # B. Sparse Search (BM25)
    tokenized_query = query.lower().split(" ")
    # Get top N scores and indices from BM25
    bm25_scores = bm25.get_scores(tokenized_query)
    top_bm25_indices = sorted(range(len(bm25_scores)), key=lambda i: bm25_scores[i], reverse=True)[:top_n]
    
    # Format sparse results to match ChromaDB output format for RRF
    sparse_res = {
        "ids": [corpus_ids[i] for i in top_bm25_indices],
        "documents": [corpus_texts[i] for i in top_bm25_indices],
        "metadatas": [corpus_metadatas[i] for i in top_bm25_indices]
    }

    # C. Check if Realtime Fallback is needed
    # (If both Dense and Sparse scores are too low, or if no results found)
    if not dense_res['ids'][0] and not sparse_res['ids']:
        fallback_data = realtime_fallback(query)
        return {"source": "fallback", "results": fallback_data}

    # D. Fuse Results using RRF
    fused_rankings = reciprocal_rank_fusion(dense_res, sparse_res)
    
    # E. Format Final Output (Top 25)
    final_results = []
    for item_id, score in fused_rankings[:top_n]:
        # Find the original data from ChromaDB to get text and metadata
        if item_id in corpus_ids:
            idx = corpus_ids.index(item_id)
            final_results.append({
                "id": item_id,
                "rrf_score": round(score, 4),
                "text": corpus_texts[idx],
                "metadata": corpus_metadatas[idx]
            })
            
    return {"source": "hybrid", "results": final_results}


# ==========================================
# Test Execution
# ==========================================
if __name__ == "__main__":
    # You can modify the query here for testing
    test_query = "Does vitamin C reduce the duration of a cold?"
    print(f"\n🔍 Executing Hybrid Search for: '{test_query}'\n")
    
    output = hybrid_retrieve(test_query, top_n=25)
    
    print(f"Retrieved {len(output['results'])} candidate chunks using {output['source']} search.\n")
    
    # --- New: Extract results and save to CSV ---
    csv_data = []
    
    for i, res in enumerate(output['results']):
        meta = res['metadata']
        
        # Format required information into a dictionary
        csv_data.append({
            "Rank": i + 1,
            "RRF_Score": round(res['rrf_score'], 4),
            "PMID": meta.get("pmid"),
            "Title": meta.get("title"),
            "Authors": meta.get("authors"),
            "Year": meta.get("year"),
            "Journal": meta.get("journal"),
            "Tags": meta.get("tags"),
            "Evidence_Text": res['text'],
            "URL": meta.get("url")
        })
        
        # Also print the top 5 in the terminal (for quick view)
        if i < 5:
            print(f"--- Rank {i+1} (RRF Score: {res['rrf_score']}) ---")
            print(f"Title: {meta.get('title')}")
            print(f"Text: {res['text'][:150]}...\n")
            
    # Convert to DataFrame and export
    df = pd.DataFrame(csv_data)
    
    # Note: Ensure CURRENT_DIR is defined in your main script, e.g., CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
    output_file = os.path.join(CURRENT_DIR, "top25_search_results.csv")
    df.to_csv(output_file, index=False, encoding="utf-8-sig")
    
    print(f"✅ Full top 25 results successfully exported to: {output_file}")