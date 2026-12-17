from dataclasses import dataclass, asdict
import re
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
    evidence: str
    articleReference: str


@dataclass
class SplitStatement():
    point: str
    credibility: str
    startIndex: int
    endIndex: int
    splitOrder: int
    evidenceSummary: str
    evidences: list


_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "can",
    "could", "do", "does", "for", "from", "had", "has", "have", "in", "into",
    "is", "it", "its", "may", "might", "more", "most", "of", "on", "or",
    "should", "such", "that", "the", "their", "these", "this", "those", "to",
    "was", "were", "which", "while", "will", "with", "would", "also", "due",
}


def _normalize_token(word: str) -> str:
    w = word.lower()
    if len(w) > 5 and w.endswith("ing"):
        return w[:-3]
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith("es"):
        return w[:-2]
    if len(w) > 3 and w.endswith("s"):
        return w[:-1]
    if len(w) > 4 and w.endswith("ed"):
        return w[:-2]
    return w


def _content_tokens(text: str) -> set[str]:
    raw_words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {_normalize_token(w) for w in raw_words if w not in _STOPWORDS}


def _find_span(full_text: str, target: str) -> tuple[int, int] | None:
    if not full_text or not target:
        return None
    cleaned = re.sub(r"\s+", " ", target).strip()
    if not cleaned:
        return None

    idx = full_text.lower().find(cleaned.lower())
    if idx != -1:
        return (idx, idx + len(cleaned))

    norm_chars: list[str] = []
    index_map: list[int] = []
    in_space = False
    for i, ch in enumerate(full_text):
        if ch.isspace():
            if not in_space and norm_chars:
                norm_chars.append(" ")
                index_map.append(i)
                in_space = True
        else:
            norm_chars.append(ch.lower())
            index_map.append(i)
            in_space = False

    norm_text = "".join(norm_chars)
    norm_idx = norm_text.find(cleaned.lower())
    if norm_idx != -1 and norm_idx < len(index_map):
        abs_start = index_map[norm_idx]
        last_idx = min(norm_idx + len(cleaned) - 1, len(index_map) - 1)
        abs_end = index_map[last_idx] + 1
        while abs_end < len(full_text) and full_text[abs_end - 1].lower() != cleaned[-1].lower():
            abs_end += 1
        return (abs_start, min(abs_end, len(full_text)))

    return None


def _split_candidate_spans(full_text: str) -> list[tuple[int, int]]:
    if not full_text:
        return []

    spans: list[tuple[int, int]] = []
    sentence_pattern = re.compile(r"[^.!?\n]+[.!?]?")
    clause_splitter = re.compile(
        r"(?:;\s+|,\s+(?:while|whereas|although|though|but|and)\s+)",
        re.IGNORECASE,
    )

    for match in sentence_pattern.finditer(full_text):
        s, e = match.start(), match.end()
        while s < e and full_text[s].isspace():
            s += 1
        while e > s and full_text[e - 1].isspace():
            e -= 1
        if e <= s:
            continue

        spans.append((s, e))

        sent_text = full_text[s:e]
        split_points = [0]
        for cm in clause_splitter.finditer(sent_text):
            split_points.append(cm.start())
            split_points.append(cm.end())
        split_points.append(len(sent_text))

        if len(split_points) > 2:
            for idx in range(0, len(split_points), 2):
                cs = s + split_points[idx]
                ce = s + split_points[idx + 1]
                while cs < ce and full_text[cs].isspace():
                    cs += 1
                while ce > cs and full_text[ce - 1].isspace():
                    ce -= 1
                if ce - cs >= 10:
                    spans.append((cs, ce))

    return spans


def _is_too_broad(text: str, full_text: str, total_points: int) -> bool:
    if total_points <= 1 or not full_text:
        return False
    return len(text.strip()) >= int(len(full_text.strip()) * 0.75)


def _best_matching_span(
    full_text: str,
    primary_texts: list[str],
    fallback_text: str,
    used_spans: set[tuple[int, int]],
) -> tuple[int, int] | None:
    candidates = _split_candidate_spans(full_text)
    if not candidates:
        return None

    claim_tokens: set[str] = set()
    for t in primary_texts:
        claim_tokens |= _content_tokens(t)

    if claim_tokens:
        best_span: tuple[int, int] | None = None
        best_score = 0.0

        for s, e in candidates:
            span_tokens = _content_tokens(full_text[s:e])
            if not span_tokens:
                continue
            overlap = len(claim_tokens & span_tokens)
            if overlap == 0:
                continue

            recall = overlap / len(claim_tokens)
            precision = overlap / len(span_tokens)
            f1 = (2 * precision * recall) / (precision + recall)
            overlaps_used = any(not (e <= us or s >= ue) for us, ue in used_spans)
            score = f1 + (0.05 if not overlaps_used else 0.0)

            if score > best_score:
                best_score = score
                best_span = (s, e)

        if best_span is not None and best_score >= 0.25:
            return best_span

    if fallback_text:
        fb_tokens = _content_tokens(fallback_text)
        best_fb_span: tuple[int, int] | None = None
        best_fb_score = 0.0

        for s, e in candidates:
            span_tokens = _content_tokens(full_text[s:e])
            if not span_tokens:
                continue
            overlap = len(fb_tokens & span_tokens)
            if overlap == 0:
                continue

            span_cov = overlap / len(span_tokens)
            recall = overlap / max(1, len(fb_tokens))
            f1 = (2 * span_cov * recall) / (span_cov + recall)
            overlaps_used = any(not (e <= us or s >= ue) for us, ue in used_spans)
            score = (0.6 * span_cov + 0.4 * f1) + (0.05 if not overlaps_used else 0.0)

            if score > best_fb_score:
                best_fb_score = score
                best_fb_span = (s, e)

        if best_fb_span is not None and best_fb_score >= 0.25:
            return best_fb_span

    return None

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

                all_evidence = []
                claim_items = []
                used_spans: set[tuple[int, int]] = set()
                total_points = len(point_rows)

                for point_id, encrypted_point, credibility, encrypted_summary in point_rows:
                    decrypted_point_raw = decryption(
                        encrypted_key,
                        encrypted_point,
                    )

                    if " ||| " in decrypted_point_raw:
                        source_text, display_claim = decrypted_point_raw.split(" ||| ", 1)
                        source_text = source_text.strip()
                        display_claim = display_claim.strip()
                    else:
                        source_text = decrypted_point_raw.strip()
                        display_claim = decrypted_point_raw.strip()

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
                        articleRef = decryption(encrypted_key, encrypted_reference)
                        all_evidence.append(articleRef)
                        evidences.append(
                            Evidence(
                                evidenceOrder=evidence_order,
                                evidence=decryption(encrypted_key, encrypted_evidence),
                                articleReference=articleRef,
                            )
                        )

                    # 1. Exact/whitespace-normalized substring match (prefer narrower display_claim first)
                    span = None
                    for candidate in (display_claim, source_text):
                        if not candidate or _is_too_broad(candidate, claim, total_points):
                            continue
                        found = _find_span(claim, candidate)
                        if found is not None:
                            span = found
                            break

                    # 2. Content-word overlap match across sentences and clauses (ignores UUID order)
                    if span is None:
                        primary = [
                            c
                            for c in (display_claim, source_text)
                            if c and not _is_too_broad(c, claim, total_points)
                        ]
                        span = _best_matching_span(
                            claim,
                            primary_texts=primary,
                            fallback_text=point_summary,
                            used_spans=used_spans,
                        )

                    if span is not None:
                        start_idx, end_idx = span
                        while start_idx < end_idx and claim[start_idx].isspace():
                            start_idx += 1
                        while end_idx > start_idx and claim[end_idx - 1].isspace():
                            end_idx -= 1
                        used_spans.add((start_idx, end_idx))
                    else:
                        start_idx, end_idx = -1, -1

                    card_title = (
                        display_claim
                        if display_claim and not _is_too_broad(display_claim, claim, total_points)
                        else (
                            claim[start_idx:end_idx]
                            if start_idx >= 0
                            else (display_claim or source_text)
                        )
                    )

                    claim_items.append(
                        SplitStatement(
                            point=card_title,
                            credibility=credibility,
                            startIndex=start_idx,
                            endIndex=end_idx,
                            splitOrder=-1,
                            evidences=sorted(evidences, key=lambda x: x.evidenceOrder),
                            evidenceSummary=point_summary,
                        )
                    )

                # Sort matched claims in reading order; place any unmatched claims at the end
                claim_items.sort(
                    key=lambda item: (
                        1 if item.startIndex < 0 else 0,
                        item.startIndex,
                        item.endIndex,
                    )
                )
                for index, item in enumerate(claim_items):
                    item.splitOrder = index

                supportedCount = sum(
                    1 for item in claim_items if item.credibility == "Trusted"
                )
                misinformationCount = sum(
                    1 for item in claim_items if item.credibility == "Misinformation"
                )
                inconclusiveCount = sum(
                    1
                    for item in claim_items
                    if item.credibility not in ("Trusted", "Misinformation")
                )

                verdict_priority = {
                    "Misinformation": 3,
                    "Inconclusive": 2,
                    "Trusted": 1,
                }

                matched_items = [
                    item
                    for item in claim_items
                    if 0 <= item.startIndex < item.endIndex <= len(claim)
                ]

                boundaries = sorted({
                    0,
                    len(claim),
                    *(item.startIndex for item in matched_items),
                    *(item.endIndex for item in matched_items),
                })

                completed_splits = []
                for i in range(len(boundaries) - 1):
                    seg_start, seg_end = boundaries[i], boundaries[i + 1]
                    if seg_end <= seg_start:
                        continue

                    overlapping = [
                        item
                        for item in matched_items
                        if item.startIndex <= seg_start and item.endIndex >= seg_end
                    ]

                    if not overlapping:
                        completed_splits.append(
                            SplitStatement(
                                point=claim[seg_start:seg_end],
                                credibility="",
                                startIndex=seg_start,
                                endIndex=seg_end,
                                splitOrder=-1,
                                evidences=[],
                                evidenceSummary="",
                            )
                        )
                    else:
                        winner = max(
                            overlapping,
                            key=lambda it: (
                                verdict_priority.get(it.credibility, 2),
                                -(it.endIndex - it.startIndex),
                            ),
                        )
                        completed_splits.append(
                            SplitStatement(
                                point=claim[seg_start:seg_end],
                                credibility=winner.credibility,
                                startIndex=seg_start,
                                endIndex=seg_end,
                                splitOrder=winner.splitOrder,
                                evidences=winner.evidences,
                                evidenceSummary=winner.evidenceSummary,
                            )
                        )

                completed_splits.sort(key=lambda x: x.startIndex)

                return {
                    "claim": [asdict(split) for split in completed_splits],
                    "claims": [asdict(item) for item in claim_items],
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
