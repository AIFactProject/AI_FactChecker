from agent_graph import crag_app


def verify_claim(raw_input: str):
    """
    Main entry point called by Person 3's FastAPI endpoint.
    Accepts raw text or a news URL and returns a validated VerificationOutput object.
    """
    initial_state = {
        "raw_input": raw_input,
        "claims": [],
        "entities": [],
        "retrieved_chunks": [],
        "reranked_chunks": [],
        "rewrite_count": 0,
        "nli_scores": {},
        "final_output": None,
        "active_claim": "",
        "search_query": "",
        "top_rerank_score": 0.0,
        "use_web_fallback": False,
    }

    final_state = crag_app.invoke(initial_state)
    return final_state["final_output"]