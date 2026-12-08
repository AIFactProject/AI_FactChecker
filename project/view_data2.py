import chromadb
import pandas as pd
import os

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CHROMA_DIR = os.path.join(CURRENT_DIR, "chroma_db")

print("Connecting to the database...")
client = chromadb.PersistentClient(path=CHROMA_DIR)
collection = client.get_collection("pubmed_evidence")

print(f"Current number of chunked documents in the database: {collection.count()}")
print("Extracting data and generating table...")

results = collection.get() 

data = []
for i in range(len(results['ids'])):
    meta = results['metadatas'][i]
    text = results['documents'][i]
    
    # Unify source IDs across PubMed and WHO
    source = meta.get("source", "Unknown")
    doc_id = meta.get("pmid") or meta.get("source_id") or "Unknown"
    
    data.append({
        "Source": source,
        "Document_ID": doc_id,
        "Title": meta.get("title", "Unknown"),
        "Authors": meta.get("authors", "N/A"),
        "Year": meta.get("year", "Unknown"),
        "Journal": meta.get("journal", "N/A"),
        "Tags": meta.get("tags", "N/A"),
        "Evidence_Text": text,
        "URL": meta.get("url", "N/A")
    })

df = pd.DataFrame(data)
output_file = os.path.join(CURRENT_DIR, "all_extracted_data.csv")
df.to_csv(output_file, index=False, encoding="utf-8-sig") 

print(f"Success! Data saved to: {output_file}")