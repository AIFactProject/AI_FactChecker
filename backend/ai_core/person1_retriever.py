import csv
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List

import requests
from rank_bm25 import BM25Okapi

from .schemas import EvidenceChunk

# Reads Person 1's CSV directly without renaming or modifying "Data processing"
CSV_PATH = (
    Path(__file__).resolve().parent.parent
    / "Data processing"
    / "all_extracted_data.csv"
)
PUBMED_BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
HTTP_HEADERS = {"User-Agent": "AI-FactChecker/1.0 (Academic Capstone; Python/requests)"}

# Lazy-loaded BM25 state (built once on first call)
_initialized = False
_bm25 = None
_corpus_chunks: List[dict] = []


def _tokenize(text: str) -> List[str]:
    """Alphanumeric lowercase tokenization so punctuation does not break BM25 matches."""
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def _sanitize_chunk_id(raw_id: str, idx: int) -> str:
    """Ensures every chunk_id is safe for inline [chunk_id] citation regex matching."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", str(raw_id or f"doc_{idx}")).strip("_")
    return cleaned or f"doc_{idx}"


def _split_abstract(text: str, chunk_size: int = 350) -> List[str]:
    """Splits a live PubMed abstract into sentence-aligned chunks."""
    if not text or not text.strip():
        return []
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks, current = [], ""
    for sentence in sentences:
        if len(current) + len(sentence) <= chunk_size:
            current = f"{current} {sentence}".strip()
        else:
            if current:
                chunks.append(current)
            current = sentence
    if current:
        chunks.append(current)
    return chunks


def _ensure_csv_loaded() -> None:
    """Loads Person 1's all_extracted_data.csv into memory and builds the BM25 index."""
    global _initialized, _bm25, _corpus_chunks
    if _initialized:
        return

    if not CSV_PATH.exists():
        print(f"[Person1 Retriever] Warning: CSV not found at {CSV_PATH}. Will use live PubMed fallback.")
        _corpus_chunks = []
        _bm25 = None
        _initialized = True
        return

    loaded = []
    doc_chunk_counts = {}

    with CSV_PATH.open(mode="r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Normalize headers in case of whitespace or escaped characters
            clean_row = {
                k.strip().replace("\\_", "_"): (v or "").strip()
                for k, v in row.items()
                if k
            }
            text = clean_row.get("Evidence_Text", "")
            if not text or text.lower() == "no abstract available.":
                continue

            source = clean_row.get("Source") or "PubMed"
            doc_id = clean_row.get("Document_ID") or f"row{len(loaded)}"
            chunk_idx = doc_chunk_counts.get(doc_id, 0)
            doc_chunk_counts[doc_id] = chunk_idx + 1

            journal = clean_row.get("Journal", "")
            if source == "WHO_IRIS":
                source_org = "WHO IRIS"
            elif journal and journal.lower() != "unknown":
                source_org = f"PubMed ({journal})"
            else:
                source_org = source

            loaded.append({
                "chunk_id": _sanitize_chunk_id(f"{doc_id}_chunk_{chunk_idx}", len(loaded)),
                "text": text,
                "source_org": source_org,
                "url": clean_row.get("URL") or f"https://pubmed.ncbi.nlm.nih.gov/{doc_id}/",
                "pub_date": clean_row.get("Year") or "Unknown",
                "study_type": clean_row.get("Tags") or "Medical Literature",
                "authors": clean_row.get("Authors") or None,
                "title": clean_row.get("Title") or None,
            })

    _corpus_chunks = loaded
    if _corpus_chunks:
        tokenized_corpus = [_tokenize(item["text"]) for item in _corpus_chunks]
        _bm25 = BM25Okapi(tokenized_corpus)
        print(f"[Person1 Retriever] Loaded {len(_corpus_chunks)} chunks from {CSV_PATH.name}.")
    else:
        _bm25 = None

    _initialized = True


def _search_local_csv(query: str, top_k: int = 25) -> List[EvidenceChunk]:
    """Runs BM25 search over Person 1's CSV corpus and normalizes scores to 0.0-1.0."""
    _ensure_csv_loaded()
    if not _bm25 or not _corpus_chunks:
        return []

    query_tokens = _tokenize(query)
    if not query_tokens:
        return []

    scores = _bm25.get_scores(query_tokens)
    ranked_indices = sorted(
        (i for i, s in enumerate(scores) if s > 0.0),
        key=lambda i: scores[i],
        reverse=True,
    )[:top_k]

    if not ranked_indices:
        return []

    max_score = float(scores[ranked_indices[0]]) or 1.0
    results: List[EvidenceChunk] = []

    for idx in ranked_indices:
        item = _corpus_chunks[idx]
        norm_score = round(min(1.0, max(0.0, float(scores[idx]) / max_score)), 4)
        results.append(
            EvidenceChunk(
                chunk_id=item["chunk_id"],
                text=item["text"],
                source_org=item["source_org"],
                url=item["url"],
                pub_date=item["pub_date"],
                study_type=item["study_type"],
                hybrid_score=norm_score,
                authors=item.get("authors"),
                title=item.get("title")
            )
        )

    return results


def _fetch_live_pubmed(query: str, max_articles: int = 8, top_k: int = 25) -> List[EvidenceChunk]:
    """
    Live PubMed E-utilities fallback for CRAG retries or topics outside all_extracted_data.csv.
    Uses only standard library XML + requests (no extra dependencies).
    """
    cleaned_query = (query or "").strip()
    if not cleaned_query:
        return []

    try:
        search_resp = requests.get(
            f"{PUBMED_BASE_URL}/esearch.fcgi",
            params={
                "db": "pubmed",
                "term": cleaned_query,
                "retmode": "json",
                "retmax": max_articles,
                "sort": "relevance",
            },
            headers=HTTP_HEADERS,
            timeout=15,
        )
        search_resp.raise_for_status()
        pmids = search_resp.json().get("esearchresult", {}).get("idlist", [])
        if not pmids:
            return []

        fetch_resp = requests.get(
            f"{PUBMED_BASE_URL}/efetch.fcgi",
            params={"db": "pubmed", "id": ",".join(pmids), "retmode": "xml"},
            headers=HTTP_HEADERS,
            timeout=20,
        )
        fetch_resp.raise_for_status()
        root = ET.fromstring(fetch_resp.text)
    except Exception as exc:
        print(f"[Person1 Retriever] Live PubMed fallback failed: {exc}")
        return []

    chunks: List[EvidenceChunk] = []
    for art_idx, art in enumerate(root.findall(".//PubmedArticle")):
        pmid = art.findtext(".//PMID")
        if not pmid:
            continue

        abstract = " ".join(
            t.text.strip() for t in art.findall(".//AbstractText") if t.text and t.text.strip()
        )
        if not abstract:
            continue

        year = art.findtext(".//PubDate/Year")
        if not year:
            medline_date = art.findtext(".//PubDate/MedlineDate", default="")
            year = medline_date[:4] if medline_date else "Unknown"

        journal = art.findtext(".//Journal/Title", default="PubMed")
        mesh_tags = [
            m.text for m in art.findall(".//MeshHeading/DescriptorName") if m.text
        ]
        study_type = ", ".join(mesh_tags[:4]) if mesh_tags else "PubMed Live Abstract"
        # article_title = "".join(art.itertext()).strip() if False else (
        #     " ".join(t.strip() for t in art.findall(".//ArticleTitle//text()") if t.strip())
        # )
        # Simpler XML element extraction without XPath text():
        title_el = art.find(".//ArticleTitle")
        article_title = ("".join(title_el.itertext()).strip() if title_el is not None else "") or None

        author_names = []
        for author in art.findall(".//AuthorList/Author"):
            last_name = (author.findtext("LastName") or "").strip()
            fore_name = (author.findtext("ForeName") or author.findtext("Initials") or "").strip()
            full_name = f"{fore_name} {last_name}".strip() or last_name
            if full_name:
                author_names.append(full_name)
        article_authors = ", ".join(author_names) if author_names else None

        for chunk_idx, chunk_text in enumerate(_split_abstract(abstract)):
            rank_score = round(1.0 / (1.0 + 0.05 * len(chunks)), 4)
            chunks.append(
                EvidenceChunk(
                    chunk_id=_sanitize_chunk_id(f"live_pmid_{pmid}_c{chunk_idx}", len(chunks)),
                    text=chunk_text,
                    source_org=f"PubMed Live ({journal})" if journal else "PubMed Live",
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    pub_date=str(year),
                    study_type=study_type,
                    hybrid_score=rank_score,
                    authors=article_authors,
                    title=article_title
                )
            )
            if len(chunks) >= top_k:
                return chunks

    print(f"[Person1 Retriever] Live PubMed returned {len(chunks)} chunks for '{cleaned_query[:60]}'.")
    return chunks


def retrieve_evidence(
    claim: str,
    entities: List[str] | None = None,
    top_k: int = 25,
    use_web_fallback: bool = False,
) -> List[EvidenceChunk]:
    """
    Unified retrieval entry point for agent_graph.py.
    - Attempt 1 (use_web_fallback=False): Searches Person 1's CSV corpus first;
      automatically supplements with live PubMed if fewer than 3 local chunks match.
    - CRAG Retry (use_web_fallback=True): Queries live PubMed directly using the
      rewritten clinical query + entities, then merges any relevant local CSV chunks.
    """
    entity_str = " ".join(entities or []).strip()

    if use_web_fallback:
        live_query = claim.strip() or entity_str
        live_chunks = _fetch_live_pubmed(live_query, max_articles=8, top_k=top_k)
        if not live_chunks and entity_str and entity_str != live_query:
            live_chunks = _fetch_live_pubmed(entity_str, max_articles=8, top_k=top_k)
        if len(live_chunks) >= top_k:
            return live_chunks[:top_k]

        local_chunks = _search_local_csv(f"{claim} {entity_str}".strip(), top_k=top_k)
        seen_ids = {c.chunk_id for c in live_chunks}
        merged = list(live_chunks)
        for chunk in local_chunks:
            if chunk.chunk_id not in seen_ids:
                merged.append(chunk)
                seen_ids.add(chunk.chunk_id)
            if len(merged) >= top_k:
                break
        return merged

    # Standard pass: search Person 1's curated CSV corpus first
    local_chunks = _search_local_csv(claim, top_k=top_k)
    if len(local_chunks) >= 3:
        return local_chunks

    # If the claim topic isn't in the 447-paper CSV, supplement via live PubMed immediately
    live_query = entity_str if entity_str else claim
    live_chunks = _fetch_live_pubmed(live_query, max_articles=6, top_k=top_k - len(local_chunks))
    return (local_chunks + live_chunks)[:top_k]