from mock_retriever import mock_retrieve_evidence
from stance_classifier import predict_stance


def run_step4_test():
    claim = "High-dose Vitamin D prevents COVID-19 infection."
    # Use the first 5 relevant mock chunks (simulating output from Step 3 reranker)
    top_5_chunks = mock_retrieve_evidence(claim=claim, entities=["Vitamin D", "COVID-19"], top_k=5)

    print(f"Testing NLI Stance Classifier on claim:\n  '{claim}'\n")
    stance_probs = predict_stance(claim=claim, top_5_chunks=top_5_chunks)

    predicted_label = max(stance_probs, key=stance_probs.get)
    confidence = stance_probs[predicted_label]

    print("NLI Probability Distribution:")
    print(f"  {stance_probs}")
    print(f"\nPredicted Stance: {predicted_label} (Confidence: {confidence:.2%})")


if __name__ == "__main__":
    run_step4_test()