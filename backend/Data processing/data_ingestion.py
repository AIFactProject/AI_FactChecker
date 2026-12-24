import os
import json
import time
import requests
import xml.etree.ElementTree as ET
from dotenv import load_dotenv
from supabase import create_client, Client
from sentence_transformers import SentenceTransformer

load_dotenv()

# --- Configuration ---
BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_DIR = os.path.join(CURRENT_DIR, "state")
os.makedirs(STATE_DIR, exist_ok=True)

SEEN_FILE = os.path.join(STATE_DIR, "seen_pmids.json")
STATE_FILE = os.path.join(STATE_DIR, "fetch_state.json")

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

# --- State Management ---
def load_json(path, default_value):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default_value

def save_json(path, data):
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(temp_path, path)

seen_pmids = set(load_json(SEEN_FILE, []))

# --- Core Fetching Function ---
def fetch_pubmed_batch(query, batch_size=50, retstart=0):
    # 1. Search PubMed to get PMIDs
    try:
        r = requests.get(f"{BASE_URL}/esearch.fcgi", params={
            "db": "pubmed", "term": query, "retmode": "json",
            "retmax": batch_size, "retstart": retstart
        }, timeout=15)
        r.raise_for_status()
        id_list = r.json().get("esearchresult", {}).get("idlist", [])
    except Exception as e:
        print(f"[esearch error] {e}")
        return [], False

    if not id_list:
        return [], True
    time.sleep(0.4)

    # 2. Fetch detailed XML
    try:
        r = requests.get(f"{BASE_URL}/efetch.fcgi", params={
            "db": "pubmed", "id": ",".join(id_list), "retmode": "xml"
        }, timeout=30)
        r.raise_for_status()
        root = ET.fromstring(r.text)
    except Exception as e:
        print(f"[efetch error] {e}")
        return [], False

    records = []
    for art in root.findall(".//PubmedArticle"):
        pmid = art.findtext(".//PMID")
        if not pmid:
            continue

        title = art.findtext(".//ArticleTitle", default="")
        abstract = " ".join(t.text for t in art.findall(".//AbstractText") if t.text)

        tags = [mesh.text for mesh in art.findall(".//MeshHeading/DescriptorName") if mesh.text]

        authors = []
        for a in art.findall(".//AuthorList/Author"):
            last_name = a.findtext("LastName", default="")
            fore_name = a.findtext("ForeName", default="")
            if last_name:
                authors.append(f"{fore_name} {last_name}".strip())

        year = art.findtext(".//PubDate/Year")
        if not year:
            medline_date = art.findtext(".//PubDate/MedlineDate", default="")
            year = medline_date[:4] if medline_date else "Unknown"

        journal = art.findtext(".//Journal/Title", default="Unknown")

        records.append({
            "pmid": str(pmid),
            "title": title,
            "authors": ", ".join(authors),
            "year": str(year),
            "journal": journal,
            "abstract": abstract,
            "tags": ", ".join(tags),
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
        })

    return records, True

# --- Chunking & Supabase Storage ---
def split_text_into_chunks(text, chunk_size=300):
    if not text:
        return ["No abstract available."]

    sentences = text.replace(". ", ".\n").split("\n")
    chunks, current_chunk = [], ""
    for sentence in sentences:
        if len(current_chunk) + len(sentence) < chunk_size:
            current_chunk += sentence + " "
        else:
            if current_chunk:
                chunks.append(current_chunk.strip())
            current_chunk = sentence + " "
    if current_chunk:
        chunks.append(current_chunk.strip())
    return chunks

def save_to_supabase(records, batch_size=100):
    if not records:
        return 0

    rows = []
    for r in records:
        chunks = split_text_into_chunks(r["abstract"])
        for i, chunk in enumerate(chunks):
            chunk_id = f"{r['pmid']}_chunk_{i}"
            rows.append({
                "id": chunk_id,
                "document": chunk,
                "source": "PubMed",
                "source_id": f"pubmed:{r['pmid']}",
                "title": r["title"],
                "authors": r["authors"],
                "year": r["year"],
                "journal": r["journal"],
                "tags": r["tags"],
                "url": r["url"]
            })

    total = 0
    for start in range(0, len(rows), batch_size):
        batch = rows[start:start + batch_size]
        texts = [item["document"] for item in batch]
        vectors = embed_texts(texts)

        payload = []
        for item, vec in zip(batch, vectors):
            row = dict(item)
            row["embedding"] = vec_to_pg_string(vec)
            payload.append(row)

        supabase.table("pubmed_evidence").upsert(payload).execute()
        total += len(payload)
        print(f"Upserted batch to Supabase: {len(payload)} rows")

    return total

def get_total_count():
    response = supabase.table("pubmed_evidence").select("id", count="exact").execute()
    return response.count if response.count is not None else 0

# --- Main Ingestion Flow ---
def run_ingestion(query, batch_size=50, max_batches=4):
    all_state = load_json(STATE_FILE, {})
    q_state = all_state.get(query, {"next_retstart": 0})
    batch_count = 0

    try:
        while True:
            if max_batches is not None and batch_count >= max_batches:
                print(f"Reached max batches ({max_batches}). Stopping ingestion.")
                break

            retstart = q_state["next_retstart"]
            print(f"[Batch {batch_count + 1}] Fetching: '{query}', offset: {retstart}")

            records, is_success = fetch_pubmed_batch(query, batch_size, retstart)

            if not is_success or not records:
                print("No more results or request failed. Stopping.")
                break

            new_records = [r for r in records if r["pmid"] not in seen_pmids]

            if new_records:
                saved_num = save_to_supabase(new_records)
                seen_pmids.update(r["pmid"] for r in new_records)
                save_json(SEEN_FILE, sorted(seen_pmids))
                print(f"Extracted and chunked {saved_num} chunks from {len(new_records)} new articles.")
            else:
                print("All records in this batch are duplicates. Skipping.")

            q_state["next_retstart"] += batch_size
            all_state[query] = q_state
            save_json(STATE_FILE, all_state)
            batch_count += 1
            time.sleep(0.4)

    except KeyboardInterrupt:
        all_state[query] = q_state
        save_json(STATE_FILE, all_state)
        print("Ingestion manually interrupted. Progress saved safely.")

    print(f"Total documents currently in Supabase table: {get_total_count()}")

# --- Execution Entry Point ---
if __name__ == "__main__":
    run_ingestion(query="vitamin C common cold", batch_size=50, max_batches=4)