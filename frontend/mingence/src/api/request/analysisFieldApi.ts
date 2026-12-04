import { apiGet, apiPost } from "./api";
import type { AnalysisFieldResponse } from "../../models/analysisFieldModel";
import { getAccessToken } from "../supabase/supabaseAuth";


export async function getAnalysisFields(
): Promise<AnalysisFieldResponse> {

    return apiGet<AnalysisFieldResponse>(
        `/getAnalysisFields`,
    );
}
