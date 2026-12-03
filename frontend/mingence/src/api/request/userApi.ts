import { apiGet, apiDelete } from "./api";
import { getAccessToken } from "../supabase/supabaseAuth";
import type { UserRoleItem } from "../../models/userInfoModel";


export async function getUserRole(
): Promise<UserRoleItem> {

    const accessToken = await getAccessToken();

    return apiGet<UserRoleItem>(
        `/getUserRole`,
        accessToken
    );
}

export async function removeUser() {
    const accessToken = await getAccessToken();
    
    return apiDelete<{
        success: boolean;
        message: string;
    }>("/removeUser", accessToken);
}