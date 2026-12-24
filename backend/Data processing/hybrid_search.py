import os
import pandas as pd
import requests
from dotenv import load_dotenv
from supabase import create_client, Client
from sentence_transformers import SentenceTransformer
from rank_bm25 import BM25Okapi

load_dotenv()

# --- Configuration ---
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError("Missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY in environment.")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

_embedder = None

def get_embedder():
    global _embedder
    if _embedder is None:
        _embedder = SentenceTransformer("all-MiniLM-L6-v2")
    return _embedder

def embed_texts(texts):
    model = get_embedder()
    vectors = model.encode(texts, normalize_embeddings=True)
    return [v.tolist() for v in vectors]

def vec_to_pg_string(vec):
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"

def fetch_all_evidence(page_size=1000):
    all_rows = []
    start = 0

    while True:
        end = start + page_size - 1
        response = (
            supabase.table("pubmed_evidence")
            .select("id,document,source,source_id,title,authors,year,journal,tags,url")
            .range(start, end)
            .execute()
        )
        rows = response.data or []
        all_rows.extend(rows)

        if len(rows) < page_size:
            break
        start += page_size

    return all_rows

def dense_match(query, match_count=25, source_filter=None):
    query_vec = embed_texts([query])[0]
    params = {
        "query_embedding": vec_to_pg_string(query_vec),
        "match_count": match_count,
        "source_filter": source_filter
    }
    response = supabase.rpc("match_pubmed_evidence", params).execute()
    return response.data or []

def build_metadata(row):
    source_id = row.get("source_id") or ""
    pmid = ""

    if source_id.startswith("pubmed:"):
        pmid = source_id.replace("pubmed:", "")
    elif row.get("source") == "PubMed":
        pmid = (row.get("id") or "").split("_chunk_")[0]

    return {
        "pmid": pmid,
        "source_id": source_id,
        "source": row.get("source"),
        "title": row.get("title"),
        "authors": row.get("authors"),
        "year": row.get("year"),
        "journal": row.get("journal"),
        "tags": row.get("tags"),
        "url": row.get("url")
    }

# ==========================================
# 1. Initialize Sparse Search (BM25)
# ==========================================
print("Initializing Sparse Search (BM25) from Supabase...")

all_rows = fetch_all_evidence()
corpus_ids = [row["id"] for row in all_rows]
corpus_texts = [row.get("document") or "" for row in all_rows]
id_to_row = {row["id"]: row for row in all_rows}

tokenized_corpus = [doc.lower().split(" ") for doc in corpus_texts]
bm25 = BM25Okapi(tokenized_corpus) if tokenized_corpus else None

print(f"BM25 Index built with {len(corpus_texts)} chunks.")

# ==========================================
# 2. Realtime Fallback (Mock/Simulated)
# ==========================================
def realtime_fallback(query, top_k=25):
    print(f"Triggering Realtime Fallback for query: '{query}'")
    return [{
        "id": "fallback_001",
        "rrf_score": 0.0,
        "text": f"Realtime data fetched for '{query}'. Please consult a trusted source for immediate advice.",
        "metadata": {
            "pmid": "",
            "source_id": "fallback_001",
            "source": "Realtime Web Search",
            "title": "General Advice",
            "authors": "N/A",
            "year": "Unknown",
            "journal": "N/A",
            "tags": "",
            "url": ""
        }
    }]

# ==========================================
# 3. Reciprocal Rank Fusion (RRF)
# ==========================================
def reciprocal_rank_fusion(dense_results, sparse_results, k=60):
    rrf_scores = {}

    for rank, item_id in enumerate(dense_results["ids"][0]):
        if item_id not in rrf_scores:
            rrf_scores[item_id] = 0.0
        rrf_scores[item_id] += 1.0 / (k + (rank + 1))

    for rank, item_id in enumerate(sparse_results["ids"]):
        if item_id not in rrf_scores:
            rrf_scores[item_id] = 0.0
        rrf_scores[item_id] += 1.0 / (k + (rank + 1))

    sorted_ids = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
    return sorted_ids

# ==========================================
# 4. Main Hybrid Retrieval Function
# ==========================================
def hybrid_retrieve(query, top_n=25, source_filter=None):
    # A. Dense Search via Supabase RPC
    dense_rows = dense_match(query, match_count=top_n, source_filter=source_filter)
    dense_ids = [row["id"] for row in dense_rows]
    dense_res = {"ids": [dense_ids]}

    # B. Sparse Search via BM25
    sparse_ids = []
    if bm25 is not None:
        tokenized_query = query.lower().split(" ")
        bm25_scores = bm25.get_scores(tokenized_query)
        top_bm25_indices = sorted(
            range(len(bm25_scores)),
            key=lambda i: bm25_scores[i],
            reverse=True
        )

        for idx in top_bm25_indices:
            row = all_rows[idx]
            if source_filter and row.get("source") != source_filter:
                continue
            sparse_ids.append(corpus_ids[idx])
            if len(sparse_ids) >= top_n:
                break

    sparse_res = {"ids": sparse_ids}

    # C. Realtime Fallback check
    if not dense_res["ids"][0] and not sparse_res["ids"]:
        fallback_data = realtime_fallback(query)
        return {"source": "fallback", "results": fallback_data}

    # D. RRF Fusion
    fused_rankings = reciprocal_rank_fusion(dense_res, sparse_res)

    # E. Format Final Output
    final_results = []
    for item_id, score in fused_rankings[:top_n]:
        row = id_to_row.get(item_id)
        if not row:
            continue

        final_results.append({
            "id": item_id,
            "rrf_score": round(score, 4),
            "text": row.get("document") or "",
            "metadata": build_metadata(row)
        })

    return {"source": "hybrid", "results": final_results}

# ==========================================
# Test Execution
# ==========================================
if __name__ == "__main__":
    test_query = "Does vitamin C reduce the duration of a cold?"
    print(f"Executing Hybrid Search for: '{test_query}'")

    output = hybrid_retrieve(test_query, top_n=25)

    print(f"Retrieved {len(output['results'])} candidate chunks using {output['source']} search.")

    csv_data = []

    for i, res in enumerate(output["results"]):
        meta = res["metadata"]

        csv_data.append({
            "Rank": i + 1,
            "RRF_Score": round(res["rrf_score"], 4),
            "PMID": meta.get("pmid") or meta.get("source_id"),
            "Title": meta.get("title"),
            "Authors": meta.get("authors"),
            "Year": meta.get("year"),
            "Journal": meta.get("journal"),
            "Tags": meta.get("tags"),
            "Evidence_Text": res["text"],
            "URL": meta.get("url")
        })

        if i < 5:
            print(f"--- Rank {i + 1} (RRF Score: {res['rrf_score']}) ---")
            print(f"Title: {meta.get('title')}")
            print(f"Text: {res['text'][:150]}...\n")

    df = pd.DataFrame(csv_data)
    output_file = os.path.join(CURRENT_DIR, "top25_search_results.csv")
    df.to_csv(output_file, index=False, encoding="utf-8-sig")

    print(f"Full top 25 results successfully exported to: {output_file}")