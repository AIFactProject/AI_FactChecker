import os
import pandas as pd
from dotenv import load_dotenv
from supabase import create_client, Client

load_dotenv()

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError("Missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY in environment.")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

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

def main():
    rows = fetch_all_evidence()
    print(f"Fetched {len(rows)} chunk rows from Supabase.")

    if not rows:
        print("No data found in Supabase.")
        return

    # Deduplicate by document source_id so each article appears once
    unique_docs = {}
    for row in rows:
        doc_id = row.get("source_id") or row.get("id")
        if doc_id not in unique_docs:
            unique_docs[doc_id] = row

    docs = list(unique_docs.values())
    print(f"Unique documents after deduplication: {len(docs)}")

    source_counts = {}
    for doc in docs:
        src = doc.get("source") or "Unknown"
        source_counts[src] = source_counts.get(src, 0) + 1
    print("Unique document source distribution:", source_counts)

    # Sample up to 100 PubMed and 100 WHO documents for test design
    pubmed_docs = [d for d in docs if (d.get("source") or "").lower() == "pubmed"][:100]
    who_docs = [d for d in docs if "who" in (d.get("source") or "").lower()][:100]
    other_docs = [
        d for d in docs
        if d not in pubmed_docs and d not in who_docs
    ][:50]

    sample = pubmed_docs + who_docs + other_docs

    data = []
    for row in sample:
        data.append({
            "Source": row.get("source"),
            "Document_ID": row.get("source_id") or row.get("id"),
            "Title": row.get("title"),
            "Year": row.get("year"),
            "Journal": row.get("journal"),
            "Tags": row.get("tags"),
            "Evidence_Text": row.get("document"),
            "URL": row.get("url")
        })

    df = pd.DataFrame(data)
    output_file = os.path.join(CURRENT_DIR, "test_design_sample.csv")
    df.to_csv(output_file, index=False, encoding="utf-8-sig")

    print(f"Saved {len(data)} unique documents to: {output_file}")

if __name__ == "__main__":
    main()