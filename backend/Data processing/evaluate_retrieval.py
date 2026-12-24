import os
from hybrid_search import hybrid_retrieve
from test_set import TEST_CASES

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))

K = 5
POOL_SIZE = 25
SOURCE_FILTER = None

def normalize_expected(expected_ids):
    normalized = set()

    for item in expected_ids:
        value = str(item).strip()
        if not value:
            continue

        normalized.add(value)

        if value.startswith("pubmed:"):
            normalized.add(value.replace("pubmed:", "", 1))
        elif value.startswith("who_iris:"):
            pass
        else:
            normalized.add(f"pubmed:{value}")

    return normalized

def collect_retrieved_ids(meta):
    candidates = set()

    pmid = meta.get("pmid")
    if pmid:
        pmid = str(pmid).strip()
        if pmid:
            candidates.add(pmid)
            candidates.add(f"pubmed:{pmid}")

    source_id = meta.get("source_id")
    if source_id:
        source_id = str(source_id).strip()
        if source_id:
            candidates.add(source_id)
            if source_id.startswith("pubmed:"):
                candidates.add(source_id.replace("pubmed:", "", 1))

    return candidates

def evaluate():
    hit_count = 0
    valid_questions = 0

    print(f"Starting HYBRID Evaluation (Top {K})...\n")

    for row in TEST_CASES:
        query = str(row.get("Query", "")).strip()
        expected_str = str(row.get("Expected_PMIDs", "")).strip()
        category = str(row.get("Category", "Unknown")).strip()

        if expected_str.lower() == "none" or not expected_str:
            print(f"[OOD Test] '{query}' -> Requires Realtime Fallback.")
            print("-" * 50)
            continue

        valid_questions += 1
        expected_raw = [p.strip() for p in expected_str.split("|") if p.strip()]
        expected_set = normalize_expected(expected_raw)

        output = hybrid_retrieve(
            query,
            top_n=POOL_SIZE,
            source_filter=SOURCE_FILTER
        )

        results = output.get("results", [])[:K]

        if not results:
            print(f"[FAIL] [{category}] '{query}' -> NOT FOUND (No results returned)")
            continue

        retrieved_set = set()
        for res in results:
            retrieved_set.update(collect_retrieved_ids(res.get("metadata", {})))

        matches = len(expected_set.intersection(retrieved_set))

        if matches > 0:
            print(f"[PASS] [{category}] '{query}' -> Found {matches} matches.")
            hit_count += 1
        else:
            print(
                f"[FAIL] [{category}] '{query}' -> NOT FOUND "
                f"(Expected: {expected_raw}, Got: {sorted(retrieved_set)})"
            )

    hit_rate = (hit_count / valid_questions) * 100 if valid_questions > 0 else 0

    print("\n" + "=" * 50)
    print(f"Valid Questions Evaluated: {valid_questions}")
    print(f"Hybrid System Hit Rate@{K}: {hit_rate:.2f}% ({hit_count}/{valid_questions})")
    print("=" * 50)

if __name__ == "__main__":
    evaluate()