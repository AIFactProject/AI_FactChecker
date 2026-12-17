
#import random
#import re
#import time
import os
from user_database.userDB import connect_to_database
from common.encryption import encryption, decryption
from api_log.logging import insert_api_log
from ai_core.verifier import verify_claims as run_ai_verifications

MAX_CLAIMS_PER_SUBMISSION = int(os.getenv("MAX_CLAIMS_PER_SUBMISSION", "5"))

# Map AI Core verdicts to Person 3's credibility labels.
# Update the values if Person 3 confirms the DB accepts all 4 labels directly.
VERDICT_TO_CREDIBILITY = {
    "SUPPORTED": "Trusted",
    "SUPPORTS": "Trusted",
    "REFUTED": "Misinformation",
    "REFUTES": "Misinformation",
    "MISLEADING": "Misinformation",
    "INCONCLUSIVE": "Inconclusive",
}


# -----------------------------------------
# Temporary Mock Evidence
# -----------------------------------------
#  LOREM_EVIDENCES = [
#     "Lorem ipsum dolor sit amet, consectetur adipiscing elit.",
#     "Sed do eiusmod tempor incididunt ut labore et dolore magna aliqua.",
#     "Ut enim ad minim veniam, quis nostrud exercitation ullamco.",
#     "Duis aute irure dolor in reprehenderit in voluptate velit esse.",
#     "Excepteur sint occaecat cupidatat non proident, sunt in culpa.",
#     "Curabitur pretium tincidunt lacus. Nulla gravida orci a odio.",
#     "Nullam varius, turpis et commodo pharetra, est eros bibendum elit.",
#     "Praesent dapibus, neque id cursus faucibus, tortor neque egestas augue.",
#     "Pellentesque fermentum dolor. Aliquam quam lectus, facilisis auctor.",
#     "Integer vitae libero ac risus egestas placerat.",
# ] 


# -----------------------------------------
# 1. Update Analysis Status
# -----------------------------------------

def update_analysis_status(input_claim_id, status):
    """
    Updates the status associated with an InputClaim.

    AnalysisStatus uses input_claim_id as its foreign key.
    """

    with connect_to_database() as conn:
        with conn.cursor() as cursor:

            cursor.execute(
                """
                UPDATE public.analysis_status
                SET status = %s
                WHERE input_claim_id = %s
                """,
                (
                    status,
                    input_claim_id,
                ),
            )

            if cursor.rowcount == 0:
                raise ValueError(
                    f"Analysis status not found for InputClaim "
                    f"{input_claim_id}"
                )


# -----------------------------------------
# 2. Generate Temporary Analysis Points
# -----------------------------------------

# def generate_test_points(article):
#     """
#     Randomly selects 2-3 sentences from the submitted article.

#     Each selected sentence receives 4-5 mock evidence entries.
#     """

#     sentences = re.split(
#         r"(?<=[.!?])\s+",
#         article.strip(),
#     )

#     sentences = [
#         sentence.strip()
#         for sentence in sentences
#         if sentence.strip()
#     ]

#     if not sentences:
#         raise ValueError(
#             "The submitted article contains no sentences."
#         )

#     number_of_points = min(
#         random.randint(2, 3),
#         len(sentences),
#     )

#     selected_sentences = random.sample(
#         sentences,
#         number_of_points,
#     )

#     points = []

#     for sentence in selected_sentences:

#         number_of_evidences = random.randint(4, 5)

#         selected_evidences = random.sample(
#             LOREM_EVIDENCES,
#             number_of_evidences,
#         )

#         evidences = []

#         for index, evidence in enumerate(
#             selected_evidences,
#             start=1,
#         ):

#             evidences.append({
#                 "evidenceOrder": index,
#                 "evidence": evidence,
#                 "articleReference": (
#                     f"https://example.com/test-evidence/"
#                     f"{random.randint(1000, 9999)}"
#                 ),
#             })

#         points.append({
#             "point": sentence,

#             "credibility": random.choice([
#                 "Trusted",
#                 "Misinformation",
#             ]),

#             "evidences": evidences,
#             "evidenceSummary": random.choice(LOREM_EVIDENCES)
#         })

#     return points


# -----------------------------------------
# 3. AI Core Verification Adapter
# -----------------------------------------

def compute_trust_score(nli_probs: dict) -> float:
    """
    Converts NLI probabilities into a 0.0-1.0 trustworthiness score:
      - High SUPPORTS        -> close to 1.0 (Trusted)
      - High NOT_ENOUGH_INFO -> around 0.5  (Uncertain)
      - High REFUTES         -> close to 0.0 (Misinformation)
    """
    supports = float(nli_probs.get("SUPPORTS", 0.0))
    nei = float(nli_probs.get("NOT_ENOUGH_INFO", 0.0))
    score = supports + (0.5 * nei)
    return round(max(0.0, min(1.0, score)), 4)


def verify_claim(article):
    outputs = run_ai_verifications(article, max_claims=MAX_CLAIMS_PER_SUBMISSION)

    points = []
    scores = []
    summaries = []

    for output in outputs:
        credibility = VERDICT_TO_CREDIBILITY.get(
            str(output.verdict or "").strip().upper(),
            "Inconclusive",
        )

        evidences = []
        for index, cit in enumerate(output.citations, start=1):
            authors = (getattr(cit, "authors", None) or cit.source_org or "Unknown Authors").strip()
            title = (getattr(cit, "title", None) or cit.source_org or "Untitled Source").strip()
            url = (cit.url or "").strip()
            article_reference = f"{authors}|{title}|{url}"

            source_label = f"[{cit.source_org}] " if cit.source_org else ""
            evidences.append({
                "evidenceOrder": index,
                "evidence": f"{source_label}{cit.quoted_passage or 'Evidence excerpt unavailable.'}",
                "articleReference": article_reference,
            })

        raw_explanation = (
            output.clinical_explanation
            or output.general_summary
            or ""
        ).strip()

        lower_exp = raw_explanation.lower()
        if (
            credibility == "Inconclusive"
            or "relevance threshold" in lower_exp
            or "query rewrite" in lower_exp
            or "grounding guardrails" in lower_exp
        ):
            evidence_summary = (
                "No sufficient evidence was found in the reviewed sources "
                "to confirm or refute this claim."
            )
        else:
            evidence_summary = raw_explanation or "No detailed explanation available."

        src_text = (
            getattr(output, "source_text", None)
            or output.claim
            or article[:300]
        ).strip()

        points.append({
            "point": output.claim or article[:300],
            "credibility": credibility,
            "evidences": evidences,
            "evidenceSummary": evidence_summary,
        })

        scores.append(compute_trust_score(output.nli_probabilities))
        if output.general_summary:
            summaries.append(output.general_summary)

    avg_score = round(sum(scores) / len(scores), 4) if scores else 0.5
    overall_summary = " ".join(summaries) if summaries else "No summary generated."

    return {
        "summary": overall_summary,
        "trustScore": avg_score,
        "points": points,
    }


# -----------------------------------------
# 4. Save Analysis Result
# -----------------------------------------

def save_analysis_result(
    analysis_claim_id,
    encrypted_key,
    result,
):
    """
    Saves the analysis summary, score, points and evidence.

    All text content is encrypted before database insertion.
    """

    encrypted_summary = encryption(
        encrypted_key,
        result["summary"],
    )

    with connect_to_database() as conn:
        with conn.cursor() as cursor:

            # Update AnalysisClaim.
            cursor.execute(
                """
                UPDATE public.analysis_claim
                SET
                    summary = %s,
                    score = %s,
                    generated_date = NOW()
                WHERE id = %s
                """,
                (
                    encrypted_summary,
                    result["trustScore"],
                    analysis_claim_id,
                ),
            )

            if cursor.rowcount == 0:
                raise ValueError(
                    f"AnalysisClaim {analysis_claim_id} no longer exists."
                )

            # Insert AnalysisPoint records.
            for point in result["points"]:

                raw_point = (point.get("point") or "").strip()
                raw_source = (point.get("sourceText") or "").strip()

                if raw_source and raw_source != raw_point:
                    combined_point_text = f"{raw_source} ||| {raw_point}"
                else:
                    combined_point_text = raw_point

                encrypted_point = encryption(
                    encrypted_key,
                    combined_point_text,
                )

                evidenceSummary = encryption(encrypted_key, point["evidenceSummary"])

                cursor.execute(
                    """
                    INSERT INTO public.analysis_point
                    (
                        id,
                        analysis_claim_id,
                        point_text,
                        credibility,
                        evidence_summary
                    )
                    VALUES (
                        gen_random_uuid(),
                        %s,
                        %s,
                        %s,
                        %s
                    )
                    RETURNING id
                    """,
                    (
                        analysis_claim_id,
                        encrypted_point,
                        point["credibility"],
                        evidenceSummary
                    ),
                )

                point_id = cursor.fetchone()[0]

                # Insert AnalysisEvidence records.
                for evidence in point["evidences"]:

                    encrypted_evidence = encryption(
                        encrypted_key,
                        evidence["evidence"],
                    )

                    encrypted_reference = encryption(
                        encrypted_key,
                        evidence["articleReference"],
                    )

                    cursor.execute(
                        """
                        INSERT INTO public.analysis_evidence
                        (
                            id,
                            analysis_point_id,
                            evidence_order,
                            evidence,
                            article_reference
                        )
                        VALUES (
                            gen_random_uuid(),
                            %s,
                            %s,
                            %s,
                            %s
                        )
                        """,
                        (
                            point_id,
                            evidence["evidenceOrder"],
                            encrypted_evidence,
                            encrypted_reference,
                        ),
                    )


# -----------------------------------------
# 5. Process Analysis
# -----------------------------------------

def process_analysis(
    analysis_claim_id,
    input_claim_id,
    encrypted_article,
    encrypted_key,
):
    """
    Background analysis workflow powered by AI Core.
    """
    try:
        insert_api_log("process_analysis", "Initiate: " + str(input_claim_id), "BACKGROUND", None)

        # Stage 1: Processing Claim (Decrypt submitted article)
        update_analysis_status(input_claim_id, "Processing Claim")
        article = decryption(encrypted_key, encrypted_article)

        # Stage 2: Gathering Evidences (Run AI Core CRAG + NLI + Citation Verifier)
        update_analysis_status(input_claim_id, "Gathering Evidences")
        result = verify_claim(article)

        # Stage 3: Formating Analysis (Encrypt and persist results to PostgreSQL)
        update_analysis_status(input_claim_id, "Formating Analysis")
        save_analysis_result(analysis_claim_id, encrypted_key, result)

        # Stage 4: Completed
        update_analysis_status(input_claim_id, "Completed")
        insert_api_log("process_analysis", "COMPLETED: " + str(input_claim_id), "BACKGROUND", None)

    except Exception as error:
        print(f"Analysis worker error for InputClaim {input_claim_id}: {error}")
        insert_api_log("process_analysis", str(error) + ": " + str(input_claim_id), "BACKGROUND ERROR", None)
        try:
            update_analysis_status(input_claim_id, "Failed")
        except Exception as status_error:
            print(f"Unable to update failed status: {status_error}")
