import os
from typing import List
import cohere
from dotenv import load_dotenv
from .schemas import EvidenceChunk, RerankResult

from pathlib import Path
from dotenv import load_dotenv

# Loads backend/ai_core/.env locally; on Render, OS env vars take precedence automatically
load_dotenv(Path(__file__).resolve().parent / ".env")

DEFAULT_RERANKER_MODEL = "rerank-v3.5"


class EvidenceReranker:
    """Calls Cohere's Cross-Encoder Rerank API to score (claim, chunk) pairs."""

    def __init__(self, model_name: str = DEFAULT_RERANKER_MODEL):
        api_key = os.getenv("COHERE_API_KEY")
        if not api_key:
            raise ValueError("COHERE_API_KEY is missing from your .env file.")
        self.model_name = model_name
        self.client = cohere.ClientV2(api_key=api_key)
        print(f"[Reranker] Connected to Cohere Rerank API ({self.model_name}).")

    def rerank(
        self,
        claim: str,
        chunks: List[EvidenceChunk],
        top_k: int = 5,
        threshold: float = 0.45,
    ) -> RerankResult:
        if not chunks:
            return RerankResult(
                claim=claim,
                total_candidates=0,
                top_score=0.0,
                needs_query_rewrite=True,
                reranked_chunks=[],
            )

        documents = [chunk.text for chunk in chunks]
        response = self.client.rerank(
            model=self.model_name,
            query=claim,
            documents=documents,
            top_n=len(chunks),
        )

        scored_chunks: List[EvidenceChunk] = []
        for item in response.results:
            original_chunk = chunks[item.index]
            prob_score = round(float(item.relevance_score), 4)
            updated_chunk = original_chunk.model_copy(update={"rerank_score": prob_score})
            scored_chunks.append(updated_chunk)

        scored_chunks.sort(key=lambda c: c.rerank_score or 0.0, reverse=True)
        top_score = scored_chunks[0].rerank_score or 0.0
        gold_chunks = [c for c in scored_chunks if (c.rerank_score or 0.0) >= threshold][:top_k]

        return RerankResult(
            claim=claim,
            total_candidates=len(chunks),
            top_score=top_score,
            needs_query_rewrite=(len(gold_chunks) == 0),
            reranked_chunks=gold_chunks,
        )