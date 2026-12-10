import chromadb
import os

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
CHROMA_DIR = os.path.join(CURRENT_DIR, "chroma_db")

client = chromadb.PersistentClient(path=CHROMA_DIR)
collection = client.get_collection("pubmed_evidence")

print(f"当前数据库里一共有 {collection.count()} 条切片数据。")

# 获取前 3 条数据看看
results = collection.get()
for i in range(len(results['ids'])):
    print(f"\n--- 数据 {i+1} ---")
    print(f"ID: {results['ids'][i]}")
    print(f"标题: {results['metadatas'][i].get('title')}")
    print(f"标签: {results['metadatas'][i].get('tags')}")
    print(f"文本片段: {results['documents'][i]}")