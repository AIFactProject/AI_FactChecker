import re
from difflib import SequenceMatcher
from typing import Dict, List, Tuple

from .schemas import CitationAudit, EvidenceChunk, VerificationOutput

# Matches bracketed citation tags such as [pmid_36070894_c1] or [who_nih_vitd_g1]
INLINE_TAG_PATTERN = re.compile(r"\[([A-Za-z0-9_\-:.]+)\]")

# Lightweight stopword set so overlap measures meaningful domain terms rather than "the" or "and"
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "can",
    "could", "did", "do", "does", "for", "from", "had", "has", "have", "in",
    "into", "is", "it", "its", "may", "might", "more", "most", "no", "not",
    "of", "on", "or", "other", "should", "such", "than", "that", "the",
    "their", "them", "there", "these", "they", "this", "to", "was", "were",
    "which", "while", "with", "would",
}


def _tokenize_content(text):
    """Lowercases text, strips inline tags, and returns meaningful content tokens."""
    cleaned = INLINE_TAG_PATTERN.sub(" ", text.lower())
    words = re.findall(r"[a-z0-9]+", cleaned)
    return [w for w in words if len(w) > 1 and w not in STOPWORDS]


def _bigrams(tokens):
    """Generates consecutive two-word pairs for phrase-level overlap."""
    if len(tokens) < 2:
        return set()
    return set(zip(tokens, tokens[1:]))


def _split_sentences(text):
    """Splits explanation text into sentences without breaking common abbreviations."""
    protected = re.sub(r"\b(Dr|Mr|Mrs|Ms|Prof|vs|e\.g|i\.e|U\.S|et al)\.", r"\1<DOT>", text)
    parts = re.split(r"(?<=[.!?])\s+", protected.strip())
    return [p.replace("<DOT>", ".").strip() for p in parts if p.strip()]


def compute_sentence_overlap(sentence, chunk_text):
    """
    Computes a 0.0 to 1.0 lexical grounding score between one explanation sentence
    and its cited evidence chunk using content-word recall (70%) + bigram recall (30%).
    """
    sent_tokens = _tokenize_content(sentence)
    chunk_tokens = _tokenize_content(chunk_text)

    if not sent_tokens or not chunk_tokens:
        return 0.0

    sent_set = set(sent_tokens)
    chunk_set = set(chunk_tokens)
    unigram_recall = len(sent_set & chunk_set) / len(sent_set)

    sent_bg = _bigrams(sent_tokens)
    chunk_bg = _bigrams(chunk_tokens)
    if sent_bg:
        bigram_recall = len(sent_bg & chunk_bg) / len(sent_bg)
        score = 0.7 * unigram_recall + 0.3 * bigram_recall
    else:
        score = unigram_recall

    return round(min(score, 1.0), 4)


def _quote_matches_chunk(quoted_passage, chunk_text, min_ratio=0.55):
    """Checks whether a cited quote actually appears in or closely matches the source chunk."""
    q_norm = re.sub(r"\s+", " ", quoted_passage.strip().lower())
    c_norm = re.sub(r"\s+", " ", chunk_text.strip().lower())
    if not q_norm:
        return False
    if q_norm in c_norm:
        return True
    # Sliding-window check via SequenceMatcher for minor punctuation edits
    matcher = SequenceMatcher(None, q_norm, c_norm)
    best_block = matcher.find_longest_match(0, len(q_norm), 0, len(c_norm))
    return (best_block.size / len(q_norm)) >= min_ratio


def verify_citations(output, reranked_chunks, min_overlap=0.20):
    """
    Main Step 6 Deterministic Guardrail:
    1. Checks every inline [chunk_id] in explanations against Top-5 reranked_chunks.
    2. Strips hallucinated [chunk_id] tags and enforces real chunk metadata on citations.
    3. Computes sentence-level overlap between each cited sentence and its source chunk(s).
    4. Attaches a CitationAudit object to the returned VerificationOutput.
    """
    valid_map: Dict[str, EvidenceChunk] = {c.chunk_id: c for c in reranked_chunks}

    all_inline_tags = INLINE_TAG_PATTERN.findall(output.clinical_explanation)
    valid_inline_tags = []
    hallucinated_tags = []

    for tag in all_inline_tags:
        if tag in valid_map:
            valid_inline_tags.append(tag)
        else:
            if tag not in hallucinated_tags:
                hallucinated_tags.append(tag)

    # Remove any hallucinated [chunk_id] tags from both explanation fields
    cleaned_clinical = output.clinical_explanation
    cleaned_general = output.general_summary
    for bad_tag in hallucinated_tags:
        pattern = re.compile(r"\s*\[" + re.escape(bad_tag) + r"\]")
        cleaned_clinical = pattern.sub("", cleaned_clinical)
        cleaned_general = pattern.sub("", cleaned_general)

    output.clinical_explanation = re.sub(r"\s{2,}", " ", cleaned_clinical).strip()
    output.general_summary = re.sub(r"\s{2,}", " ", cleaned_general).strip()

    # Validate structured Citation objects and repair metadata from authoritative chunks
    verified_citations = []
    seen_ids = set()
    for cit in output.citations:
        if cit.chunk_id not in valid_map or cit.chunk_id in seen_ids:
            continue
        real_chunk = valid_map[cit.chunk_id]
        cit.source_org = real_chunk.source_org
        cit.url = real_chunk.url
        cit.authors = real_chunk.authors
        cit.title = real_chunk.title
        # If the LLM fabricated a quote, replace with the opening excerpt of the real chunk
        if not _quote_matches_chunk(cit.quoted_passage, real_chunk.text):
            cit.quoted_passage = real_chunk.text[:220].strip() + "..."
        verified_citations.append(cit)
        seen_ids.add(cit.chunk_id)

    output.citations = verified_citations

    # Compute sentence-level overlap for every sentence carrying valid [chunk_id] tags
    sentences = _split_sentences(output.clinical_explanation)
    sentence_scores: List[float] = []
    flagged_sentences: List[str] = []

    for sent in sentences:
        tags_in_sent = [t for t in INLINE_TAG_PATTERN.findall(sent) if t in valid_map]
        if not tags_in_sent:
            continue
        # Combine text of all chunks cited in this sentence
        combined_evidence = " ".join(valid_map[t].text for t in tags_in_sent)
        overlap = compute_sentence_overlap(sent, combined_evidence)
        sentence_scores.append(overlap)
        if overlap < min_overlap:
            flagged_sentences.append(f"(overlap={overlap:.2f}) {sent}")

    total_tags = len(all_inline_tags)
    citation_precision = round(len(valid_inline_tags) / total_tags, 4) if total_tags > 0 else 1.0
    avg_overlap = round(sum(sentence_scores) / len(sentence_scores), 4) if sentence_scores else 0.0

    output.citation_audit = CitationAudit(
        total_inline_tags=total_tags,
        valid_inline_tags=len(valid_inline_tags),
        hallucinated_tags=hallucinated_tags,
        citation_precision=citation_precision,
        avg_sentence_overlap=avg_overlap,
        flagged_sentences=flagged_sentences,
    )

    return output