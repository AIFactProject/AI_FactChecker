import os
import json
import time
import requests
import chromadb

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CHROMA_DIR = os.path.join(CURRENT_DIR, "chroma_db")
STATE_DIR = os.path.join(CURRENT_DIR, "state")

os.makedirs(STATE_DIR, exist_ok=True)

SEEN_FILE = os.path.join(STATE_DIR, "seen_who_ids.json")
STATE_FILE = os.path.join(STATE_DIR, "who_fetch_state.json")

client = chromadb.PersistentClient(path=CHROMA_DIR)
collection = client.get_or_create_collection(name="pubmed_evidence", metadata={"hnsw:space": "cosine"})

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

seen_who_ids = set(load_json(SEEN_FILE, []))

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

def fetch_and_ingest_who_auto(query, batch_size=50, max_batches=None):
    all_state = load_json(STATE_FILE, {})
    q_state = all_state.get(query, {"next_page": 0})
    batch_count = 0

    print(f"Starting automatic WHO ingestion for: '{query}'...")

    # 修改后的请求头：明确标识为 API 客户端
    headers = {
        'User-Agent': 'Medical-RAG-Client/1.0 (Research Project; Python/requests)',
        'Accept': 'application/json'
    }

    try:
        while True:
            if max_batches is not None and batch_count >= max_batches:
                print(f"Reached max batches ({max_batches}). Stopping.")
                break

            current_page = q_state["next_page"]
            print(f"\n[Batch {batch_count + 1}] Fetching page {current_page}, size {batch_size}...")

            url = "https://iris.who.int/server/api/discover/search/objects"
            params = {"query": query, "size": batch_size, "page": current_page}
            
            try:
                response = requests.get(url, params=params, headers=headers, timeout=20)
                response.raise_for_status()
                data = response.json()
            except Exception as e:
                print(f"Error fetching WHO data: {e}")
                break

            objects = data.get("_embedded", {}).get("searchResult", {}).get("_embedded", {}).get("objects", [])
            
            if not objects:
                print("No more WHO results found for this query. Stopping.")
                break

            ids, documents, metadatas = [], [], []
            new_ids_count = 0

            for obj in objects:
                indexable_object = obj.get("_embedded", {}).get("indexableObject", {})
                metadata = indexable_object.get("metadata", {})
                
                title = metadata.get("dc.title", [{}])[0].get("value", "Unknown Title")
                abstract = metadata.get("dc.description.abstract", [{}])[0].get("value", "")
                handle_uri = metadata.get("dc.identifier.uri", [{}])[0].get("value", "")
                handle_id = handle_uri.split("/handle/")[-1] if "/handle/" in handle_uri else handle_uri
                
                if not handle_id:
                    continue
                    
                unified_native_id = f"who_iris:{handle_id}"
                
                if unified_native_id in seen_who_ids:
                    continue
                
                new_ids_count += 1
                seen_who_ids.add(unified_native_id)

                year = "Unknown"
                if "dc.date.issued" in metadata:
                    date_str = metadata["dc.date.issued"][0].get("value", "")
                    if date_str and len(date_str) >= 4:
                        year = date_str[:4]

                chunks = split_text_into_chunks(abstract)
                for i, chunk in enumerate(chunks):
                    chunk_id = f"{unified_native_id}_chunk_{i}"
                    ids.append(chunk_id)
                    documents.append(chunk)
                    metadatas.append({
                        "source_id": unified_native_id,
                        "source": "WHO_IRIS",
                        "title": title,
                        "year": year,
                        "url": handle_uri,
                        "tags": "WHO, Global Health",
                        "authors": "WHO"
                    })

            if ids:
                collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
                save_json(SEEN_FILE, sorted(list(seen_who_ids)))
                print(f"Successfully ingested {len(ids)} chunks from {new_ids_count} new articles.")
            else:
                print("All records in this batch were duplicates or empty.")

            q_state["next_page"] = current_page + 1
            all_state[query] = q_state
            save_json(STATE_FILE, all_state)
            
            batch_count += 1
            time.sleep(1)

    except KeyboardInterrupt:
        all_state[query] = q_state
        save_json(STATE_FILE, all_state)
        print("\nIngestion manually interrupted. Progress saved safely.")

    print(f"\nTotal documents in vector database: {collection.count()}")

if __name__ == "__main__":
    fetch_and_ingest_who_auto("vitamin C", batch_size=50, max_batches=5)