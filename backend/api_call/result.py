from dataclasses import dataclass, asdict
import uuid
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from user_database.userAuth import get_current_user
from user_database.userDB import connect_to_database
from common.encryption import decryption
from api_call.user import get_or_create_user_key
from api_call.analysis import delete_existing_claim
from api_log.logging import insert_api_log


router = APIRouter(tags=["Result"])


@dataclass
class Evidence():
    evidenceOrder: int
    evidence : str
    articleReference : str
    
@dataclass
class SplitStatement():
    point: str
    credibility: str
    startIndex : int
    endIndex: int
    splitOrder: int
    evidenceSummary: str
    evidences: []

@router.get("/getClaimHistory")
def get_results(
    current_user=Depends(get_current_user),
):
    
    try:
        user_id = str(current_user.id)
        
        insert_api_log("getClaimHistory", "Initiate", "API", user_id)
        # Retrieve the encrypted user key.
        encrypted_key = get_or_create_user_key(current_user)

        with connect_to_database() as conn:
            with conn.cursor() as cursor:

                cursor.execute(
                    """
                    SELECT
                        ic.id,
                        ic.article_brief,
                        COALESCE(
                            ac.generated_date,
                            ic.submitted_date
                        ) AS submit_time,
                        COALESCE(ac.score, 0.0) AS score,
                        COALESCE(point_counts.point_count, 0)
                            AS point_count
                    FROM public.input_claim ic
                    LEFT JOIN public.analysis_claim ac
                        ON ac.input_claim_id = ic.id
                    LEFT JOIN LATERAL (
                        SELECT COUNT(*) AS point_count
                        FROM public.analysis_point ap
                        WHERE ap.analysis_claim_id = ac.id
                    ) point_counts ON TRUE
                    WHERE ic.user_id = %s
                    ORDER BY
                        COALESCE(
                            ac.generated_date,
                            ic.submitted_date
                        ) DESC,
                        ic.id DESC
                    """,
                    (user_id,)
                )

                rows = cursor.fetchall()

                claims = []

                for row in rows:
                    claims.append({
                        "id": str(row[0]),
                        "article_brief": decryption(
                            encrypted_key,
                            row[1]
                        ) + "...",
                        "submit_time": row[2],
                        "score": row[3],
                        "point_count": row[4]
                    })

                return {
                    "claims": claims
                }

    except Exception as e:
        
        insert_api_log("getClaimHistory", str(e), "ERROR", user_id)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve results: {str(e)}"
        )

class RemoveClaimRequest(BaseModel):
    analysis_id: uuid.UUID

@router.post("/removeClaim")
def get_results(
    analysis: RemoveClaimRequest,
    current_user=Depends(get_current_user),
):
    
    try:
        user_id = str(current_user.id)
        insert_api_log("removeClaim", "Initiate: " + str(analysis.analysis_id), "API", user_id)
                
        with connect_to_database() as conn:
            with conn.cursor() as cursor:
                delete_existing_claim(
                    cursor,
                    analysis.analysis_id,
                    user_id,
                )

                return

    except Exception as e:
        
        insert_api_log("removeClaim", str(e), "ERROR", user_id)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve results: {str(e)}"
        )


@router.get("/getClaimArticle/{analysis_id}")
def get_analysis(
    analysis_id: uuid.UUID,
    current_user=Depends(get_current_user),
):

    try:
        user_id = str(current_user.id)

        insert_api_log("getClaimArticle", "Initiate: " + str(analysis_id), "API", user_id)
        # Retrieve the encrypted user key.
        encrypted_key = get_or_create_user_key(current_user)

        with connect_to_database() as conn:
            with conn.cursor() as cursor:

                # Retrieve the analysis and its status.
                cursor.execute(
                    """
                    SELECT
                        ic.article,
                        ic.field_id
                    FROM public.input_claim ic
                    WHERE ic.id = %s
                      AND ic.user_id = %s
                    """,
                    (
                        analysis_id,
                        user_id,
                    ),
                )

                analysis = cursor.fetchone()

                if not analysis:
                    raise HTTPException(
                        status_code=404,
                        detail="Analysis not found."
                    )

                encrypted_article = analysis[0]

                # Decrypt analysis summary.
                article = decryption(
                    encrypted_key,
                    encrypted_article,
                )
                
                return {
                    "article": article,
                    "analysisFieldId": str(analysis[1])
                }

    except HTTPException:
        raise

    except Exception as error:
        print(f"Get claim article error: {error}")

        insert_api_log("getClaimArticle", str(error), "ERROR", user_id)
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve article."
        )


@router.get("/getClaimResult/{claim_id}")
def get_analysis(
    claim_id: uuid.UUID,
    current_user=Depends(get_current_user),
):
    
    try:
        user_id = str(current_user.id)

        insert_api_log("getClaimResult", "Initiate: " + str(claim_id), "API", user_id)
        # Retrieve the encrypted user key.
        encrypted_key = get_or_create_user_key(current_user)

        with connect_to_database() as conn:
            with conn.cursor() as cursor:

                # Retrieve the analysis and its status.
                cursor.execute(
                    """
                    SELECT
                        ac.id,
                        ac.summary,
                        ac.score,
                        ast.status,
                        ic.article,
                        ac.generated_date,
                        ic.article_brief
                    FROM public.input_claim ic
                    JOIN public.analysis_claim ac
                        ON ic.id = ac.input_claim_id
                    JOIN public.analysis_status ast
                        ON ast.input_claim_id = ic.id
                    WHERE ic.id = %s
                      AND ic.user_id = %s
                    """,
                    (
                        claim_id,
                        user_id,
                    ),
                )

                analysis = cursor.fetchone()

                if not analysis:
                    raise HTTPException(
                        status_code=404,
                        detail="Analysis not found."
                    )

                analysis_id_db = analysis[0]
                encrypted_summary = analysis[1]
                score = analysis[2]
                status = analysis[3]
                encrypted_claim = analysis[4]
                generated_date = analysis[5]
                encrypted_brief = analysis[6]

                if status != "Completed":
                    raise HTTPException(
                        status_code=409,
                        detail="Analysis has not completed."
                    )

                # Decrypt analysis summary.
                summary = decryption(
                    encrypted_key,
                    encrypted_summary,
                )

                claim = decryption(
                    encrypted_key,
                    encrypted_claim,
                )

                brief = decryption(
                    encrypted_key,
                    encrypted_brief,
                ) + "..."

                # Retrieve analysis points.
                cursor.execute(
                    """
                    SELECT
                        id,
                        point_text,
                        credibility,
                        evidence_summary
                    FROM public.analysis_point
                    WHERE analysis_claim_id = %s
                    ORDER BY id
                    """,
                    (analysis_id_db,),
                )

                point_rows = cursor.fetchall()

                points = []

                all_evidence = []

                supportedCount = 0
                misinformationCount = 0
                inconclusiveCount = 0

                splits = []

                upperClaim = str.upper(claim)

                for point_id, encrypted_point, credibility, encrypted_summary in point_rows:

                    if (credibility == "Trusted"):
                        supportedCount += 1
                    elif (credibility == "Misinformation"):
                        misinformationCount += 1
                    else:
                        inconclusiveCount += 1

                    point_text = decryption(
                        encrypted_key,
                        encrypted_point,
                    )

                    point_summary = decryption(
                        encrypted_key,
                        encrypted_summary,
                    )

                    # Retrieve supporting evidence.
                    cursor.execute(
                        """
                        SELECT
                            evidence_order,
                            evidence,
                            article_reference
                        FROM public.analysis_evidence
                        WHERE analysis_point_id = %s
                        ORDER BY evidence_order
                        """,
                        (point_id,),
                    )

                    evidence_rows = cursor.fetchall()

                    evidences = []

                    for (
                        evidence_order,
                        encrypted_evidence,
                        encrypted_reference,
                    ) in evidence_rows:

                        articleRef = decryption(encrypted_key, encrypted_reference,)
                        all_evidence.append(articleRef)

                        # evidences.append({
                        #     "evidenceOrder": evidence_order,

                        #     "evidence": decryption(
                        #         encrypted_key,
                        #         encrypted_evidence,
                        #     ),

                        #     "articleReference": articleRef,
                        # })
                        evidences.append(Evidence(evidenceOrder = evidence_order, 
                                                  evidence = decryption(encrypted_key,encrypted_evidence),
                                                  articleReference = articleRef))

                    upperText = str.upper(point_text)
                    search = upperClaim.find(upperText) if upperText else -1

                    if search != -1:
                        splits.append(
                            SplitStatement(
                                point=claim[search:search + len(upperText)],
                                credibility=credibility,
                                startIndex=search,
                                endIndex=search + len(upperText),
                                evidences=sorted(evidences, key=lambda x: x.evidenceOrder),
                                splitOrder=-1,
                                evidenceSummary=point_summary,
                            )
                        )

                    splits.append(
                        SplitStatement(point = point_text, 
                                       credibility = credibility, 
                                       startIndex = search,
                                       endIndex = search + len(upperText),
                                       evidences = sorted(evidences, key=lambda x: x.evidenceOrder),
                                       splitOrder = -1, evidenceSummary=point_summary)
                    )

                    # points.append({
                    #     "point": point_text,
                    #     "credibility": credibility,
                    #     "evidences": evidences,
                    # })

                splits.sort(key=lambda x: x.startIndex)

                for index, split in enumerate(splits):
                        split.splitOrder = index

                completed_splits = []
                cursor = 0

                for split in splits:
                    if split.startIndex < cursor:
                        continue
                    if split.startIndex > cursor:
                        completed_splits.append(
                            SplitStatement(
                                point=claim[cursor:split.startIndex],
                                credibility="",
                                startIndex=cursor,
                                endIndex=split.startIndex,
                                splitOrder=-1,
                                evidences=[],
                                evidenceSummary=""
                            )
                        )

                    # Append existing split
                    completed_splits.append(split)

                    cursor = max(cursor, split.endIndex)

                if cursor < len(claim):
                    completed_splits.append(
                        SplitStatement(
                            point=claim[cursor:],
                            credibility="",
                            startIndex=cursor,
                            endIndex=len(claim),
                            splitOrder=-1,
                            evidences=[],
                            evidenceSummary=""
                        )
                    )

                completed_splits.sort(key=lambda x: x.startIndex)

                return {
                    "claim": [asdict(split) for split in completed_splits],
                    "status": status,
                    "summary": summary,
                    "trustScore": score,
                    "sourcesCount": len(set(all_evidence)),
                    "generatedDate": generated_date,
                    "title": brief,
                    "supportedCount": supportedCount,
                    "misinformationCount": misinformationCount,
                    "inconclusiveCount": inconclusiveCount
                }

    except HTTPException:
        raise

    except Exception as error:
        print(f"Get claim result error: {error}")

        insert_api_log("getClaimResult", str(error), "ERROR", user_id)
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve claim result."
        )
