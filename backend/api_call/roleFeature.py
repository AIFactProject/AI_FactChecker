import uuid
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from psycopg.rows import dict_row

from user_database.userAuth import get_current_user
from user_database.userDB import connect_to_database
from api_log.logging import insert_api_log


router = APIRouter(tags=["RoleFeatures"])


@router.get("/getAnalysisRoles")
def get_analysis_role():
    
    insert_api_log("getAnalysisRoles", "Initiate", "API", None)
    try:
        with connect_to_database() as conn:
            with conn.cursor(row_factory=dict_row) as cursor:

                cursor.execute(
                    """
                    SELECT DISTINCT ON (title)
                        id,
                        title,
                        description,
                        features,
                        side_ads,
                        analysis_ads,
                        max_stored_claim,
                        max_evidence_per_claim,
                        price
                    FROM public.analysis_role
                    WHERE start_date <= NOW() AND 
                    (end_date IS NULL OR end_date > NOW())
                    ORDER BY title, start_date DESC
                    """
                )

                rows = cursor.fetchall()

                roles = []
                
                for row in rows:
                    roles.append({
                        "id": str(row["id"]),
                        "title": row["title"],
                        "description": row["description"],
                        "features": row["features"],
                        "sideAds": bool(row["side_ads"]),
                        "analysisAds": bool(row["analysis_ads"]),
                        "maxStoredClaim": row["max_stored_claim"],
                        "maxEvidencePerClaim": row["max_evidence_per_claim"],
                        "price": float(row["price"] or 0)
                    })

                return {
                    "roles": roles
                }

    except Exception as e:
        print(e)
        
        insert_api_log("getAnalysisRoles", str(e), "ERROR", None)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve roles: {str(e)}"
        )


class PurchaseAnalysisRoleRequest(BaseModel):
    roleId: uuid.UUID

@router.post("/purchaseAnalysisRole")
def purchase_analysis_role(
    role: PurchaseAnalysisRoleRequest,
    current_user=Depends(get_current_user),
):
    
    try:
        user_id = str(current_user.id)
        
        insert_api_log("purchaseAnalysisRole", "Initiate: " + str(role.roleId), "API", user_id)

        with connect_to_database() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO public.user_role
                    (
                        id,
                        user_id,
                        analysis_role_id,
                        start_date,
                        end_date
                    )
                    VALUES (
                        gen_random_uuid(),
                        %s,
                        %s,
                        NOW(),
                        NOW() + INTERVAL '1 month'
                    )
                    RETURNING id
                    """,
                    (
                        user_id,
                        role.roleId,
                    ),
                )

                return
    except Exception as e:
        insert_api_log("purchaseAnalysisRole", str(e), "ERROR", user_id)
        print(e)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to purchase role: {str(e)}"
        )