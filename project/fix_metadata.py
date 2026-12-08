import chromadb
import os

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CHROMA_DIR = os.path.join(CURRENT_DIR, "chroma_db")

client = chromadb.PersistentClient(path=CHROMA_DIR)
collection = client.get_collection("pubmed_evidence")

print("Fetching all data from database to fix metadata...")
results = collection.get()

ids_to_update = []
new_metadatas = []

updated_count = 0

for i in range(len(results['ids'])):
    chunk_id = results['ids'][i]
    meta = results['metadatas'][i]
    
    # Check if source is missing or Unknown
    current_source = meta.get("source", "Unknown")
    current_source_id = meta.get("source_id", "")
    current_pmid = meta.get("pmid", "")
    
    needs_update = False
    
    # If it's an old PubMed record (no source_id, or source is Unknown)
    if current_source == "Unknown" or not current_source:
        meta["source"] = "PubMed"
        needs_update = True
        
    # Fix the Document ID if it's missing or wrong
    if not current_source_id:
        if current_pmid:
            meta["source_id"] = str(current_pmid)
        else:
            # If pmid is missing, extract from chunk_id (e.g., "12345_chunk_0" -> "12345")
            extracted_id = chunk_id.split("_chunk_")[0]
            meta["source_id"] = extracted_id
        needs_update = True

    if needs_update:
        ids_to_update.append(chunk_id)
        new_metadatas.append(meta)
        updated_count += 1

if updated_count > 0:
    print(f"Found {updated_count} old records. Updating metadata...")
    # Batch update in chunks of 500 to avoid memory issues
    batch_size = 500
    for i in range(0, len(ids_to_update), batch_size):
        batch_ids = ids_to_update[i:i+batch_size]
        batch_metas = new_metadatas[i:i+batch_size]
        collection.update(
            ids=batch_ids,
            metadatas=batch_metas
        )
    print("Metadata update complete!")
else:
    print("All records already have correct metadata. No updates needed.")