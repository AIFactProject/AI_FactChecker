import os
import re
from typing import List
from dotenv import load_dotenv
from google import genai
from google.genai import types
from .schemas import ClaimExtractionResult
from html.parser import HTMLParser
import urllib.request
from .gemini_helper import call_gemini_with_retry
from difflib import get_close_matches

# Load GEMINI_API_KEY from ai_core/.env
from pathlib import Path

# Loads backend/ai_core/.env locally; on Render, OS env vars take precedence automatically
load_dotenv(Path(__file__).resolve().parent / ".env")

# Initialize the Google GenAI client once
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# Regex pattern to catch common medical dosages (e.g., "1,000 mg", "400 IU/day", "500 mcg")
DOSAGE_PATTERN = re.compile(
    r"\b\d+(?:,\d{3})*(?:\.\d+)?\s*(?:mg|mcg|g|ml|mL|IU|iu|units|%|grams|milligrams)(?:\s*/\s*(?:day|week|kg|dose))?\b",
    re.IGNORECASE,
)


class SimpleHTMLTextExtractor(HTMLParser):
    """Pure-Python HTML text extractor (avoids lxml DLL blocks on Windows)."""

    def __init__(self):
        super().__init__()
        self._skip_tags = {"script", "style", "noscript", "header", "footer", "nav"}
        self._skip_depth = 0
        self._chunks = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() in self._skip_tags:
            self._skip_depth += 1

    def handle_endtag(self, tag):
        if tag.lower() in self._skip_tags and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data):
        if self._skip_depth == 0:
            text = data.strip()
            if text:
                self._chunks.append(text)

    def get_text(self):
        return " ".join(self._chunks)


def fetch_or_clean_text(user_input: str):
    """If the user pastes a news URL, fetch and strip HTML; otherwise clean raw text."""
    cleaned = user_input.strip()
    if cleaned.startswith(("http://", "https://")):
        req = urllib.request.Request(
            cleaned,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            html_content = resp.read().decode("utf-8", errors="ignore")

        parser = SimpleHTMLTextExtractor()
        parser.feed(html_content)
        extracted = re.sub(r"\s+", " ", parser.get_text()).strip()
        if not extracted:
            raise ValueError("Webpage was fetched, but no readable text could be extracted.")
        return extracted

    return re.sub(r"\s+", " ", cleaned)


def segment_sentences(text: str) -> List[str]:
    """Splits text into sentences while avoiding breaks on common abbreviations (Dr., U.S., etc.)."""
    protected = re.sub(r"\b(Dr|Mr|Mrs|Ms|Prof|vs|e\.g|i\.e|U\.S)\.", r"\1<DOT>", text)
    raw_sentences = re.split(r"(?<=[.!?])\s+", protected)
    return [s.replace("<DOT>", ".").strip() for s in raw_sentences if s.strip()]


def extract_dosages_regex(text: str) -> List[str]:
    """Deterministic local NLP helper to catch numerical dosages."""
    return list(dict.fromkeys(match.group(0).strip() for match in DOSAGE_PATTERN.finditer(text)))


def extract_claims_and_entities(user_input: str, max_claims: int = 5) -> ClaimExtractionResult:
    """
    Main Step 2 Function:
    1. Cleans raw text or scrapes URL
    2. Segments sentences
    3. Filters out non-verifiable opinions (check-worthiness)
    4. Decomposes compound sentences into standalone atomic claims
    5. Extracts structured entities (Disease, Drug/Chemical, Dosage, Population)
    """
    clean_text = fetch_or_clean_text(user_input)
    sentences = segment_sentences(clean_text)

    numbered_sentences = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(sentences))

    prompt = f"""
You are a precision NLP Claim Decomposition and Named Entity Recognition engine for a fact-checking system.

Analyze the numbered sentences below and perform three strict tasks:
1. CHECK-WORTHINESS FILTERING: Ignore opinions, value judgments, questions, or vague commentary (e.g., "I think healthcare is too expensive"). Only keep sentences containing verifiable factual claims.
2. ATOMIC CLAIM DECOMPOSITION: Split compound factual sentences into separate, standalone atomic claims. Resolve all pronouns ("it", "they", "this supplement") so each atomic_claim makes complete sense on its own without needing the rest of the article, while copying original_sentence character-for-character from the numbered sentences above without rewording or reordering phrases. Return at most {max_claims} primary check-worthy claims.For each claim, also provide `source_text`: copy the exact substring character-for-character from `original_sentence` that corresponds to this atomic claim—do NOT rephrase, paraphrase, or alter punctuation in `source_text`. Return at most {max_claims} primary check-worthy claims.
3. ENTITY EXTRACTION: For each atomic claim, extract structured entities into:
   - diseases (conditions, viruses, symptoms)
   - drugs_or_chemicals (medications, supplements, foods, interventions)
   - dosages (amounts, frequencies, timeframes)
   - populations (demographics, patient groups)

Sentences to analyze:
{numbered_sentences}
If the user submits a factual yes/no question (e.g., 'Can vitamin C shorten a cold?' or 'Does coffee cause heart disease?'), convert it into a neutral declarative factual claim (e.g., 'Vitamin C shortens the duration of a cold.') and extract its entities normally. Only return an empty claims list for pure opinions, greetings, or non-factual statements.
"""

    response = call_gemini_with_retry(
        client,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ClaimExtractionResult,
            temperature=0.0,  # Deterministic output
        ),
    )

    result = ClaimExtractionResult.model_validate_json(response.text)
    result.total_sentences_analyzed = len(sentences)

    # Filter safety check + merge any regex-detected dosages that the LLM might have missed
    verified_claims = []
    for claim_obj in result.claims:
        if not claim_obj.check_worthy:
            continue

        raw_orig = (claim_obj.original_sentence or "").strip()
        if raw_orig in sentences:
            claim_obj.original_sentence = raw_orig
        elif sentences and raw_orig:
            matches = get_close_matches(raw_orig, sentences, n=1, cutoff=0.6)
            if matches:
                claim_obj.original_sentence = matches[0]
        raw_source = (getattr(claim_obj, "source_text", "") or "").strip()
        raw_source = re.sub(
            r",?\s*\b(and|but|while|whereas|or|so)\s*$",
            "",
            raw_source,
            flags=re.IGNORECASE,
        ).strip(" ,")
        if not raw_source:
            claim_obj.source_text = claim_obj.original_sentence or claim_obj.atomic_claim

        regex_dosages = extract_dosages_regex(claim_obj.atomic_claim)
        merged_dosages = list(dict.fromkeys(claim_obj.entities.dosages + regex_dosages))
        claim_obj.entities.dosages = merged_dosages
        verified_claims.append(claim_obj)

    result.claims = verified_claims[:max_claims]
    return result