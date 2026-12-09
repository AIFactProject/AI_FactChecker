import os
import requests
from dotenv import load_dotenv
from huggingface_hub import InferenceClient

from pathlib import Path
from dotenv import load_dotenv

# Loads backend/ai_core/.env locally; on Render, OS env vars take precedence automatically
load_dotenv(Path(__file__).resolve().parent / ".env")

HF_TOKEN = os.getenv("HF_TOKEN")
NLI_MODEL_REPO = os.getenv("NLI_MODEL_REPO", "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli")
# Optional: If you host your custom fine-tuned weights on a Free 16GB Hugging Face Space, set this URL in .env
NLI_SPACE_URL = os.getenv("NLI_SPACE_URL")

VALID_LABELS = ("SUPPORTS", "REFUTES", "NOT_ENOUGH_INFO")

# Maps common NLI model label names (in case you test with an off-the-shelf MNLI/FEVER checkpoint first)
LABEL_ALIAS_MAP = {
    "SUPPORTS": "SUPPORTS",
    "SUPPORT": "SUPPORTS",
    "ENTAILMENT": "SUPPORTS",
    "LABEL_0": "SUPPORTS",
    "REFUTES": "REFUTES",
    "CONTRADICT": "REFUTES",
    "CONTRADICTION": "REFUTES",
    "LABEL_1": "REFUTES",
    "NOT_ENOUGH_INFO": "NOT_ENOUGH_INFO",
    "NEUTRAL": "NOT_ENOUGH_INFO",
    "NOINFO": "NOT_ENOUGH_INFO",
    "LABEL_2": "NOT_ENOUGH_INFO",
}


def _normalize_single_prediction(raw_scores):
    """Converts API output list [{'label': ..., 'score': ...}] into standard 3-class probability dict."""
    probs = {label: 0.0 for label in VALID_LABELS}
    for item in raw_scores:
        raw_label = str(item["label"]).strip().upper()
        mapped = LABEL_ALIAS_MAP.get(raw_label)
        if mapped:
            probs[mapped] += float(item["score"])

    total = sum(probs.values())
    if total <= 0:
        return {"SUPPORTS": 0.0, "REFUTES": 0.0, "NOT_ENOUGH_INFO": 1.0}
    return {k: v / total for k, v in probs.items()}


def _score_pair_remote(claim, evidence_text):
    """Scores a single (claim, evidence) pair via a Hugging Face Space or InferenceClient."""
    # Option 1: Dedicated Free 16GB Hugging Face Space (Recommended for custom fine-tuned weights)
    if NLI_SPACE_URL:
        response = requests.post(
            f"{NLI_SPACE_URL.rstrip('/')}/predict",
            json={"claim": claim, "evidence": evidence_text},
            headers={"Authorization": f"Bearer {HF_TOKEN}"} if HF_TOKEN else {},
            timeout=30,
        )
        response.raise_for_status()
        return _normalize_single_prediction(response.json()["scores"])

    # Option 2: Hugging Face InferenceClient (Zero server setup for supported models)
    client = InferenceClient(provider="hf-inference", api_key=HF_TOKEN)
    # Format premise (evidence) and hypothesis (claim) pair for NLI classification
    pair_input = f"{evidence_text} [SEP] {claim}"
    result = client.text_classification(pair_input, model=NLI_MODEL_REPO)
    raw_list = [{"label": item.label, "score": item.score} for item in result]
    return _normalize_single_prediction(raw_list)


def predict_stance(claim, top_5_chunks):
    """
    Main Step 4 Function:
    Evaluates the claim against each of the top reranked EvidenceChunk objects
    and aggregates them into a calibrated probability distribution:
    {"SUPPORTS": float, "REFUTES": float, "NOT_ENOUGH_INFO": float}
    """
    if not top_5_chunks:
        return {"SUPPORTS": 0.0, "REFUTES": 0.0, "NOT_ENOUGH_INFO": 1.0}

    chunk_results = []
    for chunk in top_5_chunks:
        probs = _score_pair_remote(claim=claim, evidence_text=chunk.text)
        # Prefer Step 3 rerank_score; fall back to Step 1 hybrid_score
        relevance_weight = chunk.rerank_score if chunk.rerank_score is not None else chunk.hybrid_score
        relevance_weight = max(float(relevance_weight), 0.1)
        chunk_results.append((probs, relevance_weight))

    # Check if any high-relevance chunk gives a decisive signal (Supports or Refutes > 0.5)
    decisive_chunks = [
        (p, w) for p, w in chunk_results
        if (p["SUPPORTS"] >= 0.5 or p["REFUTES"] >= 0.5)
    ]

    # If decisive evidence exists, weight primarily by those decisive chunks so neutral background
    # passages do not dilute a clear clinical support or refutation
    active_set = decisive_chunks if decisive_chunks else chunk_results

    weighted_totals = {label: 0.0 for label in VALID_LABELS}
    total_weight = 0.0

    for probs, weight in active_set:
        for label in VALID_LABELS:
            weighted_totals[label] += probs[label] * weight
        total_weight += weight

    aggregated = {
        label: round(weighted_totals[label] / total_weight, 4)
        for label in VALID_LABELS
    }

    # Fix tiny rounding drift so probabilities sum to exactly 1.0000
    drift = round(1.0 - sum(aggregated.values()), 4)
    top_label = max(aggregated, key=aggregated.get)
    aggregated[top_label] = round(aggregated[top_label] + drift, 4)

    return aggregated