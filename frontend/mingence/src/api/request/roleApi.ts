import { apiGet, apiPost } from "./api";
import type { AnalysisRoleItem } from "../../models/roleModel";
import { getAccessToken } from "../supabase/supabaseAuth";


export async function getAnalysisRoles(
): Promise<AnalysisRoleItem> {

    return apiGet<AnalysisRoleItem>(
        `/getAnalysisRoles`,
    );
}


export async function purchaseAnalysisRole(
    roleId: string
): Promise<void> {

    const accessToken = await getAccessToken();

    return apiPost<void>(
        "/purchaseAnalysisRole",
        {
            roleId: roleId,
        },
        accessToken
    );
}

