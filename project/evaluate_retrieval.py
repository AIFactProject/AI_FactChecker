import pandas as pd
import os
from hybrid_search import hybrid_retrieve

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))

try:
    df = pd.read_csv("test_set.csv")
except FileNotFoundError:
    print("Error: test_set.csv not found. Please generate it first.")
    exit()

hit_count = 0
valid_questions = 0
K = 5

print(f"Starting HYBRID Evaluation (Top {K})...\n")

for index, row in df.iterrows():
    query = row['Query']
    expected_str = str(row['Expected_PMIDs']).strip()
    category = row['Category']
    
    # Handle OOD cases
    if expected_str == 'None' or pd.isna(row['Expected_PMIDs']):
        print(f"[OOD Test] '{query}' -> Requires Realtime Fallback.")
        print("-" * 50)
        continue

    valid_questions += 1
    # Split by pipe to support multiple expected IDs (e.g., "12345|who_iris:xxx")
    expected_ids = [p.strip() for p in expected_str.split('|')]
    
    output = hybrid_retrieve(query, top_n=K)
    
    if not output['results']:
        print(f"[FAIL] [{category}] '{query}' -> NOT FOUND (No results returned)")
        continue
        
    retrieved_ids = []
    for res in output['results']:
        # Read unified ID from metadata
        doc_id = res['metadata'].get('pmid') or res['metadata'].get('source_id')
        if doc_id:
            retrieved_ids.append(str(doc_id))
    
    matches = 0
    for r_id in retrieved_ids:
        if r_id in expected_ids:
            matches += 1
            
    if matches > 0:
        print(f"[PASS] [{category}] '{query}' -> Found {matches} matches.")
        hit_count += 1
    else:
        print(f"[FAIL] [{category}] '{query}' -> NOT FOUND (Expected: {expected_ids}, Got: {retrieved_ids})")

hit_rate = (hit_count / valid_questions) * 100 if valid_questions > 0 else 0

print("\n" + "="*50)
print(f"Valid Questions Evaluated: {valid_questions}")
print(f"Hybrid System Hit Rate@{K}: {hit_rate:.2f}% ({hit_count}/{valid_questions})")
print("="*50)