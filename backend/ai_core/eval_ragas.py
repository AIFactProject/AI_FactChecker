import json
import os
import random
import tarfile
import time
import urllib.request

import matplotlib.pyplot as plt
import pandas as pd
from dotenv import load_dotenv
from google import genai
from ragas.embeddings import GoogleEmbeddings
from ragas.llms import llm_factory
from ragas.metrics.collections import AnswerRelevancy, Faithfulness

from agent_graph import generate_verdict_node
from reranker import EvidenceReranker
from schemas import EvidenceChunk
from stance_classifier import predict_stance

load_dotenv()

# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------
DATA_DIR = os.path.join("data", "raw")
CHECKPOINT_FILE = "eval_results_100.jsonl"
CSV_OUTPUT_FILE = "ragas_benchmark_results.csv"
CHART_OUTPUT_FILE = "ragas_benchmark_chart.png"

TOTAL_SAMPLES = 100
HEALTHVER_COUNT = 70
SCIFACT_COUNT = 30
RANDOM_SEED = 42

# Pause between API-heavy claims to stay comfortably inside free-tier rate limits
SLEEP_BETWEEN_CLAIMS_SEC = 4.0
MAX_RETRIES = 4

# Flip to True once Person 1's live Qdrant retriever is merged into the monorepo
USE_LIVE_RETRIEVER = False

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
RAGAS_JUDGE_MODEL = os.getenv("RAGAS_JUDGE_MODEL", "gemini-2.5-flash")

RAW_TO_UNIFIED = {
    "supports": "SUPPORTED",
    "support": "SUPPORTED",
    "refutes": "REFUTED",
    "contradict": "REFUTED",
    "neutral": "INCONCLUSIVE",
    "noinfo": "INCONCLUSIVE",
    "not_enough_info": "INCONCLUSIVE",
}


# ---------------------------------------------------------
# 1. Load & Stratify 100 Benchmark Claims (HealthVer + SciFact)
# ---------------------------------------------------------
def ensure_datasets_downloaded():
    os.makedirs(DATA_DIR, exist_ok=True)
    hv_test_path = os.path.join(DATA_DIR, "healthver_test.csv")
    if not os.path.exists(hv_test_path):
        print("[Data] Downloading HealthVer test split into data/raw/...")
        urllib.request.urlretrieve(
            "https://raw.githubusercontent.com/sarrouti/HealthVer/master/data/healthver_test.csv",
            hv_test_path,
        )

    sf_claims_path = os.path.join(DATA_DIR, "scifact", "data", "claims_dev.jsonl")
    sf_corpus_path = os.path.join(DATA_DIR, "scifact", "data", "corpus.jsonl")
    if not (os.path.exists(sf_claims_path) and os.path.exists(sf_corpus_path)):
        print("[Data] Downloading SciFact archive into data/raw/...")
        tar_path = os.path.join(DATA_DIR, "scifact_data.tar.gz")
        urllib.request.urlretrieve(
            "https://scifact.s3-us-west-2.amazonaws.com/release/latest/data.tar.gz",
            tar_path,
        )
        with tarfile.open(tar_path, "r:gz") as tar:
            tar.extractall(os.path.join(DATA_DIR, "scifact"))

    return hv_test_path, sf_claims_path, sf_corpus_path


def _stratified_sample(records, total_n, seed=42):
    rng = random.Random(seed)
    by_label = {}
    for rec in records:
        by_label.setdefault(rec["gold_label"], []).append(rec)

    labels = sorted(by_label.keys())
    per_class = total_n // len(labels)
    sampled = []
    leftovers = []

    for lbl in labels:
        pool = by_label[lbl][:]
        rng.shuffle(pool)
        sampled.extend(pool[:per_class])
        leftovers.extend(pool[per_class:])

    rng.shuffle(leftovers)
    while len(sampled) < total_n and leftovers:
        sampled.append(leftovers.pop())

    return sampled[:total_n]


def load_100_test_claims():
    hv_test_path, sf_claims_path, sf_corpus_path = ensure_datasets_downloaded()

    # Load HealthVer test pairs
    hv_df = pd.read_csv(hv_test_path)
    hv_df.columns = [c.strip().lower() for c in hv_df.columns]
    hv_records = []
    for idx, row in hv_df.iterrows():
        lbl = RAW_TO_UNIFIED.get(str(row["label"]).strip().lower())
        claim = str(row["claim"]).strip()
        evidence = str(row["evidence"]).strip()
        if lbl and claim and evidence:
            hv_records.append({
                "sample_id": f"hv_test_{idx}",
                "dataset": "HealthVer",
                "claim": claim,
                "evidence_text": evidence,
                "gold_label": lbl,
            })

    # Load SciFact dev claims + rationale abstracts
    corpus = {}
    with open(sf_corpus_path, "r", encoding="utf-8") as f:
        for line in f:
            doc = json.loads(line)
            corpus[str(doc["doc_id"])] = doc["abstract"]

    sf_records = []
    with open(sf_claims_path, "r", encoding="utf-8") as f:
        for line in f:
            item = json.loads(line)
            claim = item["claim"].strip()
            ev_dict = item.get("evidence", {})
            if ev_dict:
                for doc_id, rats in ev_dict.items():
                    sents = corpus.get(str(doc_id), [])
                    if not sents:
                        continue
                    for r_idx, rat in enumerate(rats):
                        lbl = RAW_TO_UNIFIED.get(str(rat["label"]).strip().lower())
                        ev_text = " ".join(
                            sents[i] for i in rat.get("sentences", []) if i < len(sents)
                        ).strip()
                        if lbl and ev_text:
                            sf_records.append({
                                "sample_id": f"sf_dev_{item['id']}_{doc_id}_{r_idx}",
                                "dataset": "SciFact",
                                "claim": claim,
                                "evidence_text": ev_text,
                                "gold_label": lbl,
                            })
                            break
                    break
            else:
                cited = item.get("cited_doc_ids", [])
                if cited and str(cited[0]) in corpus:
                    ev_text = " ".join(corpus[str(cited[0])][:3]).strip()
                    sf_records.append({
                        "sample_id": f"sf_dev_{item['id']}_nei",
                        "dataset": "SciFact",
                        "claim": claim,
                        "evidence_text": ev_text,
                        "gold_label": "INCONCLUSIVE",
                    })

    hv_sample = _stratified_sample(hv_records, HEALTHVER_COUNT, seed=RANDOM_SEED)
    sf_sample = _stratified_sample(sf_records, SCIFACT_COUNT, seed=RANDOM_SEED)
    combined = hv_sample + sf_sample
    print(f"[Data] Loaded {len(combined)} benchmark claims ({len(hv_sample)} HealthVer + {len(sf_sample)} SciFact).")
    return combined


# ---------------------------------------------------------
# 2. Retry Helper for Transient 503 / 429 API Errors
# ---------------------------------------------------------
def call_with_retry(fn, *args, **kwargs):
    delay = 5.0
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            err_str = str(exc)
            if attempt == MAX_RETRIES:
                raise
            print(f"    [Retry {attempt}/{MAX_RETRIES}] Transient error: {err_str[:120]}. Waiting {delay:.0f}s...")
            time.sleep(delay)
            delay *= 2


# ---------------------------------------------------------
# 3. Run Pipeline + RAGAS Scoring Loop
# ---------------------------------------------------------
def build_ragas_scorers():
    """Initializes RAGAS v0.4 Faithfulness and AnswerRelevancy with Google GenAI."""
    genai_client = genai.Client(api_key=GEMINI_API_KEY)
    judge_llm = llm_factory(RAGAS_JUDGE_MODEL, provider="google", client=genai_client)
    judge_embeddings = GoogleEmbeddings(client=genai_client)

    faithfulness_scorer = Faithfulness(llm=judge_llm)
    relevancy_scorer = AnswerRelevancy(llm=judge_llm, embeddings=judge_embeddings)
    return faithfulness_scorer, relevancy_scorer


def run_single_claim_pipeline(sample, reranker):
    """Runs Steps 3, 4, 5, and 6 for one benchmark claim."""
    claim = sample["claim"]

    if USE_LIVE_RETRIEVER:
        # Swap in Person 1's real retriever import once ready
        from part1_retrieval.retriever import retrieve_evidence
        candidates = retrieve_evidence(claim=claim, entities=[], top_k=25)
    else:
        candidates = [
            EvidenceChunk(
                chunk_id=f"{sample['sample_id']}_c1",
                text=sample["evidence_text"],
                source_org=sample["dataset"],
                url="https://pubmed.ncbi.nlm.nih.gov/",
                pub_date="2024-01",
                study_type="Benchmark Literature",
                hybrid_score=0.95,
            )
        ]

    # Step 3: Cross-Encoder Reranking (Cohere)
    rerank_res = call_with_retry(
        reranker.rerank, claim=claim, chunks=candidates, top_k=5, threshold=0.20
    )
    top_chunks = rerank_res.reranked_chunks if rerank_res.reranked_chunks else candidates[:5]

    # Step 4: Fine-Tuned DeBERTa NLI Stance Classifier (Modal remote inference)
    nli_scores = call_with_retry(predict_stance, claim=claim, top_5_chunks=top_chunks)

    # Step 5 + Step 6: Grounded LLM Synthesis + Deterministic verify_citations()
    node_state = {
        "active_claim": claim,
        "reranked_chunks": top_chunks,
        "nli_scores": nli_scores,
        "rewrite_count": 0,
    }
    synth_res = call_with_retry(generate_verdict_node, node_state)
    output = synth_res["final_output"]

    return output, top_chunks


def load_completed_ids():
    completed = {}
    if os.path.exists(CHECKPOINT_FILE):
        with open(CHECKPOINT_FILE, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    completed[rec["sample_id"]] = rec
    return completed


def main():
    samples = load_100_test_claims()
    completed_map = load_completed_ids()
    print(f"[Checkpoint] Found {len(completed_map)} already evaluated claims in {CHECKPOINT_FILE}.")

    reranker = EvidenceReranker()
    faithfulness_scorer, relevancy_scorer = build_ragas_scorers()

    for idx, sample in enumerate(samples, start=1):
        sid = sample["sample_id"]
        if sid in completed_map:
            continue

        print(f"\n[{idx}/{len(samples)}] Evaluating {sid} ({sample['dataset']})...")
        try:
            output, used_chunks = run_single_claim_pipeline(sample, reranker)

            # Combine general + technical explanation as the full RAG response evaluated by RAGAS
            full_response = f"{output.general_summary}\n\n{output.clinical_explanation}"
            contexts = [c.text for c in used_chunks]

            # Compute RAGAS Faithfulness & Answer Relevancy
            faith_res = call_with_retry(
                faithfulness_scorer.score,
                user_input=sample["claim"],
                response=full_response,
                retrieved_contexts=contexts,
            )
            rel_res = call_with_retry(
                relevancy_scorer.score,
                user_input=sample["claim"],
                response=full_response,
            )

            faith_val = float(faith_res.value) if faith_res.value is not None else None
            rel_val = float(rel_res.value) if rel_res.value is not None else None

            audit = output.citation_audit
            row = {
                "sample_id": sid,
                "dataset": sample["dataset"],
                "claim": sample["claim"],
                "gold_label": sample["gold_label"],
                "predicted_verdict": output.verdict,
                "verdict_match": int(output.verdict == sample["gold_label"]),
                "confidence_score": output.confidence_score,
                "ragas_faithfulness": round(faith_val, 4) if faith_val is not None else None,
                "ragas_answer_relevancy": round(rel_val, 4) if rel_val is not None else None,
                "citation_precision": audit.citation_precision if audit else None,
                "avg_sentence_overlap": audit.avg_sentence_overlap if audit else None,
                "hallucinated_tag_count": len(audit.hallucinated_tags) if audit else 0,
            }

            # Append immediately so progress is never lost
            with open(CHECKPOINT_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            completed_map[sid] = row

            print(
                f"  Verdict: {row['predicted_verdict']} (Gold: {row['gold_label']}) | "
                f"Faithfulness: {row['ragas_faithfulness']} | "
                f"Relevancy: {row['ragas_answer_relevancy']} | "
                f"Cit. Precision: {row['citation_precision']}"
            )

        except Exception as exc:
            print(f"  [ERROR] Skipped {sid} after retries: {exc}")

        time.sleep(SLEEP_BETWEEN_CLAIMS_SEC)

    # ---------------------------------------------------------
    # 4. Aggregate Final Report Table & Save Chart
    # ---------------------------------------------------------
    results_df = pd.DataFrame(list(completed_map.values()))
    results_df.to_csv(CSV_OUTPUT_FILE, index=False)

    print("\n================ FINAL 100-CLAIM RAGAS BENCHMARK ================")
    print(f"Claims Evaluated:            {len(results_df)}")
    print(f"Mean RAGAS Faithfulness:     {results_df['ragas_faithfulness'].mean():.4f}")
    print(f"Mean RAGAS Answer Relevancy: {results_df['ragas_answer_relevancy'].mean():.4f}")
    print(f"Mean Citation Precision:     {results_df['citation_precision'].mean():.4f}")
    print(f"Mean Sentence Overlap:       {results_df['avg_sentence_overlap'].mean():.4f}")
    print(f"Total Hallucinated Tags:     {int(results_df['hallucinated_tag_count'].sum())}")
    print("\nBreakdown by Dataset:")
    print(
        results_df.groupby("dataset")[
            ["ragas_faithfulness", "ragas_answer_relevancy", "citation_precision", "avg_sentence_overlap"]
        ].mean().round(4)
    )

    # Plot Faithfulness vs Answer Relevancy distribution for your final report
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    results_df["ragas_faithfulness"].dropna().hist(ax=axes[0], bins=10, color="#2563EB", edgecolor="white")
    axes[0].set_title("RAGAS Faithfulness Distribution (N=100)")
    axes[0].set_xlabel("Faithfulness Score (0.0 to 1.0)")
    axes[0].set_ylabel("Number of Claims")

    results_df["ragas_answer_relevancy"].dropna().hist(ax=axes[1], bins=10, color="#10B981", edgecolor="white")
    axes[1].set_title("RAGAS Answer Relevancy Distribution (N=100)")
    axes[1].set_xlabel("Answer Relevancy Score")
    axes[1].set_ylabel("Number of Claims")

    plt.tight_layout()
    plt.savefig(CHART_OUTPUT_FILE, dpi=300)
    print(f"\nSaved CSV to {CSV_OUTPUT_FILE} and chart to {CHART_OUTPUT_FILE}.")


if __name__ == "__main__":
    main()