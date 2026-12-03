export interface RoleItem {
    id: string;
    title: string;
    description: string;
    features: string;
    sideAds: boolean;
    analysisAds: boolean;
    maxStoredClaim: number;
    maxEvidencePerClaim: number;
    price: number;
}

export interface AnalysisRoleItem {
    roles: RoleItem[]
}
