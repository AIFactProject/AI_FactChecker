import chromadb
import pandas as pd
import os

# Automatically locate the current folder
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CHROMA_DIR = os.path.join(CURRENT_DIR, "chroma_db")

print("Connecting to the database...")
# 1. Connect to the database
client = chromadb.PersistentClient(path=CHROMA_DIR)
collection = client.get_collection("pubmed_evidence")

print(f"Current number of chunked documents in the database: {collection.count()}")
print("Extracting data and generating table...")

# 2. Get all data
results = collection.get() 

# 3. Format into a table
data = []
for i in range(len(results['ids'])):
    meta = results['metadatas'][i]
    text = results['documents'][i]
    data.append({
        "PMID": meta.get("pmid"),
        "Title": meta.get("title"),
        "Authors": meta.get("authors"),
        "Year": meta.get("year"),
        "Journal": meta.get("journal"),
        "Tags": meta.get("tags"),
        "Evidence_Text": text,
        "URL": meta.get("url")
    })

# 4. Export as a CSV file
df = pd.DataFrame(data)
output_file = os.path.join(CURRENT_DIR, "all_extracted_data.csv")

# Use utf-8-sig to prevent garbled characters when opening in Excel
df.to_csv(output_file, index=False, encoding="utf-8-sig") 

print(f"✅ Success! Data saved to: {output_file}")
print("Please go to the left file directory and double-click all_extracted_data.csv to view.")