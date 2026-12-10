export interface ClaimHistoryItem {
    id: string;
    article_brief: string;
    submit_time: string;
    score: number;
    point_count: number;
}

export interface ClaimHistoryResponse {
    claims: ClaimHistoryItem[];
}

export type ScoreTone = "gray" | "red" | "amber" | "green";

export interface HistoryItem extends ClaimHistoryItem  {
    meta: string;
    tone: ScoreTone;
    day: string;
}

export interface ClaimItem {
    article: string;
    analysisFieldId: string;
}

export interface ClaimResultEvidence {
    evidenceOrder: number;
    evidence: string;
    articleReference: string;
}

export interface ClaimResultStatement {
    point: string;
    credibility: string;
    startIndex: number;
    endIndex: number;
    splitOrder: number;
    evidences: ClaimResultEvidence[];
    evidenceSummary: string;
}

export interface ClaimResultResponse {
    claim: ClaimResultStatement[];
    status: "Completed";
    summary: string;
    trustScore: number | null;
    sourcesCount: number;
    generatedDate: string;
    title: string;
    supportedCount: number;
    misinformationCount: number;
    inconclusiveCount: number;
}