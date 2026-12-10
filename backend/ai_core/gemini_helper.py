import os
import random
import time
from pathlib import Path
from dotenv import load_dotenv
from google.genai.errors import APIError, ServerError

load_dotenv(Path(__file__).resolve().parent / ".env")

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def get_model_chain():
    """
    Returns an ordered, deduplicated list of Gemini models to try:
    primary model first, followed by fallback model(s).
    """
    primary = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    fallbacks_raw = os.getenv("GEMINI_FALLBACK_MODELS", "gemini-3.6-flash")
    fallbacks = [m.strip() for m in fallbacks_raw.split(",") if m.strip()]

    candidates = [primary] + fallbacks
    seen = set()
    ordered_models = []
    for model_name in candidates:
        if model_name and model_name not in seen:
            seen.add(model_name)
            ordered_models.append(model_name)
    return ordered_models


def call_gemini_with_retry(client, contents, config=None, models=None, max_retries=3):
    """
    Calls Gemini with exponential backoff and automatic fallback to secondary models
    when transient 5xx ServerError or 429 rate-limit errors occur.
    """
    model_chain = models or get_model_chain()
    last_error = None

    for idx, model_name in enumerate(model_chain):
        for attempt in range(1, max_retries + 1):
            try:
                return client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
            except (ServerError, APIError) as exc:
                last_error = exc
                status_code = getattr(exc, "code", None)
                is_retryable = isinstance(exc, ServerError) or status_code in RETRYABLE_STATUS_CODES

                if not is_retryable:
                    # Non-transient error (e.g., 400 invalid prompt, 401 bad key) - fail immediately
                    raise

                if attempt < max_retries:
                    # Exponential backoff (2s, 4s, ...) plus small jitter
                    wait_sec = (2 ** attempt) + random.uniform(0.2, 0.8)
                    print(
                        f"  [Gemini API] {model_name} failed ({type(exc).__name__} {status_code}). "
                        f"Retrying in {wait_sec:.1f}s (attempt {attempt}/{max_retries})..."
                    )
                    time.sleep(wait_sec)
                else:
                    print(
                        f"  [Gemini API] {model_name} exhausted {max_retries} attempts "
                        f"({type(exc).__name__} {status_code})."
                    )

        if idx < len(model_chain) - 1:
            print(f"  [Gemini API] Switching to fallback model: {model_chain[idx + 1]}...")

    raise last_error