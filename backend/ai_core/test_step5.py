from verifier import verify_claim


def run_step5_tests():
    # --- TEST 1: Standard Path (Evidence found on Attempt #1) ---
    print("==========================================================")
    print("TEST 1: DIRECT RETRIEVAL PATH (NO REWRITE NEEDED)")
    print("==========================================================")
    result_1 = verify_claim("High-dose Vitamin D prevents COVID-19 infection.")
    print("\n--- FINAL JSON OUTPUT (TEST 1) ---")
    print(result_1.model_dump_json(indent=2))

    # --- TEST 2: Corrective RAG Path (Triggers Query Rewrite + Live Fallback) ---
    print("\n==========================================================")
    print("TEST 2: CORRECTIVE RAG LOOP (LAYPERSON TO CLINICAL REWRITE)")
    print("==========================================================")
    result_2 = verify_claim("Drinking energy drinks causes an instant heart attack in healthy people.")
    print("\n--- FINAL JSON OUTPUT (TEST 2) ---")
    print(result_2.model_dump_json(indent=2))


if __name__ == "__main__":
    run_step5_tests()