import uuid
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from psycopg.rows import dict_row

from user_database.userAuth import get_current_user
from user_database.userDB import connect_to_database
from api_log.logging import insert_api_log


router = APIRouter(tags=["AnalysisField"])


@router.get("/getAnalysisFields")
def get_analysis_fields():
    
    insert_api_log("getAnalysisFields", "Initiate", "API", None)
    try:
        with connect_to_database() as conn:
            with conn.cursor(row_factory=dict_row) as cursor:

                cursor.execute(
                    """
                    SELECT
                        id,
                        description
                    FROM public.analysis_field
                    ORDER BY type_index
                    """
                )

                rows = cursor.fetchall()

                analysisFields = []
                
                for row in rows:
                    analysisFields.append({
                        "id": str(row["id"]),
                        "description": row["description"],
                    })

                return {
                    "analysisFields": analysisFields
                }

    except Exception as e:
        print(e)
        
        insert_api_log("getAnalysisFields", str(e), "ERROR", None)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve roles: {str(e)}"
        )


