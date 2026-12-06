import os
import json
import time
import requests
import xml.etree.ElementTree as ET
import pandas as pd
import chromadb

# --- Configuration ---
BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CHROMA_DIR = os.path.join(CURRENT_DIR, "chroma_db")
STATE_DIR = os.path.join(CURRENT_DIR, "state")
CSV_DIR = os.path.join(CURRENT_DIR, "raw_csv")

for folder in [CHROMA_DIR, STATE_DIR, CSV_DIR]:
    os.makedirs(folder, exist_ok=True)

SEEN_FILE = os.path.join(STATE_DIR, "seen_pmids.json")
STATE_FILE = os.path.join(STATE_DIR, "fetch_state.json")
COLLECTION_NAME = "pubmed_evidence"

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

    if not id_list: return [], True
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
        if not pmid: continue

        title = art.findtext(".//ArticleTitle", default="")
        abstract = " ".join(t.text for t in art.findall(".//AbstractText") if t.text)
        
        # Extract MeSH Tags
        tags = [mesh.text for mesh in art.findall(".//MeshHeading/DescriptorName") if mesh.text]
        
        # Extract Authors
        authors = []
        for a in art.findall(".//AuthorList/Author"):
            last_name = a.findtext("LastName", default="")
            fore_name = a.findtext("ForeName", default="")
            if last_name: authors.append(f"{fore_name} {last_name}".strip())

        # Extract Year and Journal
        year = art.findtext(".//PubDate/Year")
        if not year:
            medline_date = art.findtext(".//PubDate/MedlineDate", default="")
            year = medline_date[:4] if medline_date else "Unknown"
        journal = art.findtext(".//Journal/Title", default="Unknown")

        # Assemble article data
        records.append({
            "pmid": str(pmid),
            "title": title,
            "authors": ", ".join(authors),
            "year": str(year),
            "journal": journal,
            "abstract": abstract,
            "tags": ", ".join(tags), 
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        })
    return records, True

# --- ChromaDB Storage & Chunking ---
def get_chroma_collection():
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    return client.get_or_create_collection(name=COLLECTION_NAME, metadata={"hnsw:space": "cosine"})

def split_text_into_chunks(text, chunk_size=300):
    """Split long text into chunks based on sentences for evidence retrieval."""
    if not text: return ["No abstract available."]
    
    sentences = text.replace(". ", ".\n").split("\n")
    chunks, current_chunk = [], ""
    for sentence in sentences:
        if len(current_chunk) + len(sentence) < chunk_size:
            current_chunk += sentence + " "
        else:
            if current_chunk: chunks.append(current_chunk.strip())
            current_chunk = sentence + " "
    if current_chunk: chunks.append(current_chunk.strip())
    return chunks

def save_to_chroma(collection, records):
    if not records: return 0
    
    ids, documents, metadatas = [], [], []
    
    for r in records:
        # Split abstract into chunks, each chunk is stored as an independent piece of evidence
        chunks = split_text_into_chunks(r["abstract"])
        for i, chunk in enumerate(chunks):
            chunk_id = f"{r['pmid']}_chunk_{i}" 
            ids.append(chunk_id)
            documents.append(chunk) 
            metadatas.append({
                "pmid": r["pmid"],
                "title": r["title"],
                "authors": r["authors"],
                "year": r["year"],
                "journal": r["journal"],
                "tags": r["tags"],  
                "url": r["url"],
                "evidence_type": "Abstract Section" 
            })
            
    if ids:
        collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
    return len(records)

# --- Main Ingestion Flow ---
def run_ingestion(query, batch_size=50, max_batches=4):
    collection = get_chroma_collection()
    all_state = load_json(STATE_FILE, {})
    q_state = all_state.get(query, {"next_retstart": 0})
    batch_count = 0

    try:
        while True:
            if max_batches is not None and batch_count >= max_batches:
                print(f"\n✅ Reached max batches ({max_batches}). Stopping ingestion.")
                break

            retstart = q_state["next_retstart"]
            print(f"\n📦 [Batch {batch_count + 1}] Fetching: '{query}', offset: {retstart}")

            records, is_success = fetch_pubmed_batch(query, batch_size, retstart)
            
            if not is_success or not records: 
                print("🎉 No more results or request failed. Stopping.")
                break

            new_records = [r for r in records if r["pmid"] not in seen_pmids]
            
            if new_records:
                saved_num = save_to_chroma(collection, new_records)
                seen_pmids.update(r["pmid"] for r in new_records)
                save_json(SEEN_FILE, sorted(seen_pmids)) 
                print(f"  ✅ Extracted and chunked {saved_num} articles into the vector database.")
            else:
                print("  ⏭️ All records in this batch are duplicates. Skipping.")

            q_state["next_retstart"] += batch_size
            all_state[query] = q_state
            save_json(STATE_FILE, all_state)
            batch_count += 1
            time.sleep(0.4)
            
    except KeyboardInterrupt:
        # Safely catch Ctrl+C and save progress
        all_state[query] = q_state
        save_json(STATE_FILE, all_state)
        print("\n\n🛑 Ingestion manually interrupted. Progress saved safely.")
    
    print(f"\n📊 Total documents currently in vector database: {collection.count()}")


# --- Evidence Search Function (Kept for future backend use) ---
def search_evidence(query_text, n_results=3):
    """This function is ready to be hooked up to your frontend/API later."""
    print(f"\n🔍 Searching for evidence: '{query_text}'")
    collection = get_chroma_collection()
    results = collection.query(query_texts=[query_text], n_results=n_results)
    
    if not results['documents'][0]: 
        print("No relevant evidence found.")
        return

    for i in range(len(results['documents'][0])):
        meta = results['metadatas'][0][i]
        evidence_text = results['documents'][0][i]
        distance = results['distances'][0][i]
        
        print(f"\n--- 📑 Evidence Chunk {i+1} (Similarity: {1 - distance:.4f}) ---")
        print(f"💡 Source: {meta['title']}")
        print(f"🏷️ Tags: {meta['tags']}")
        print(f"📝 Text: \"{evidence_text}\"")
        print(f"🔗 URL: {meta['url']}")


# --- Execution Entry Point ---
if __name__ == "__main__":
    # Fetch exactly 4 batches (4 * 50 = 200 articles) per run.
    # If you want to fetch more next time, just change max_batches to a larger number (e.g., 10).
    # If you want to fetch ALL available results until the end, set max_batches=None.
    run_ingestion(query="vitamin C common cold", batch_size=50, max_batches=4)
    
    # ---------------------------------------------------------
    # FUTURE: Uncomment the line below when your frontend is ready
    # search_evidence("Does vitamin C reduce the duration of a cold?", n_results=2)
    # ---------------------------------------------------------