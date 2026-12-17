import { useState, useEffect } from "react";
import type { Page } from "../../common/types";
import { Icon } from "../../common/Icon";
import { HistorySidebar } from "../../common/HistorySidebar";
import type { HistoryItem } from "../../models/resultModel";
import type { ClaimResultResponse, ClaimResultStatement, ClaimResultEvidence } from "../../models/resultModel";
import { getClaimResult } from "../../api/request/resultApi";
import type { RoleItem } from "../../models/roleModel";

function formatEvidenceSummary(
  summary: string,
  evidences: ClaimResultEvidence[]
): string {
  if (!summary) return "";

  const pmidToOrder = new Map<string, number>();
  for (const ev of evidences) {
    const match = ev.articleReference.match(/pubmed\.ncbi\.nlm\.nih\.gov\/(\d+)/i);
    if (match && !pmidToOrder.has(match[1])) {
      pmidToOrder.set(match[1], ev.evidenceOrder);
    }
  }

  const chunkTokenRegex = /^(?:[a-z0-9]+_)+(?:chunk_?\d+|c\d+)$/i;

  const formatted = summary.replace(/\[([^\]]+)\]/g, (fullMatch, inner: string) => {
    const tokens = inner
      .split(/[,;]+/)
      .map((t) => t.trim())
      .filter(Boolean);

    if (tokens.length === 0 || !tokens.every((t) => chunkTokenRegex.test(t))) {
      return fullMatch;
    }

    const orders = new Set<number>();
    for (const token of tokens) {
      const idMatch = token.match(/(?:^|_)(\d+)_(?:chunk_?\d+|c\d+)$/i);
      if (idMatch) {
        const order = pmidToOrder.get(idMatch[1]);
        if (order !== undefined) {
          orders.add(order);
        }
      }
    }

    if (orders.size === 0) {
      return "";
    }

    const sorted = Array.from(orders).sort((a, b) => a - b);
    return `[${sorted.join(", ")}]`;
  });

  return formatted
    .replace(/\s+([.,;:!?])/g, "$1")
    .replace(/\s{2,}/g, " ")
    .trim();
}


export function ResultsPage({ 
  inputClaimId,
  navigate, 
  onEdit,
  historyItems,
  onHistoryChange,
  userRole,
}: { 
  inputClaimId: string;
  navigate: (p: Page) => void; 
  onEdit: () => void;
  historyItems: HistoryItem[] | null;
  onHistoryChange: (items: HistoryItem[]) => void;
  userRole: RoleItem | null;
}) {
  const [selected, setSelected] = useState<number | null>(0);

  const [currentClaim, setCurrentClaim] = useState<ClaimResultResponse | null>(null);

    
    function ClaimBreakdown({
        split,
        navigate
    }: {
        split: ClaimResultStatement;
        navigate: (p: Page) => void;
    }) {
        const tone =
            split.credibility === "Trusted"
                ? "green"
                : split.credibility === "Misinformation"
                    ? "red"
                    : "gray";

        const evidences = [...split.evidences].sort(
            (a, b) => a.evidenceOrder - b.evidenceOrder
        );

        return (
            <div className="inline-claim-breakdown">

                <div className="claim-detail">
                    <span className={`badge ${tone}`}>
                        {split.credibility.toUpperCase()}
                    </span>

                    <h3>{formatEvidenceSummary(split.evidenceSummary, evidences)}</h3>
                </div>

                <div className="evidence-heading">
                    <span>
                        {split.credibility === "Misinformation"
                            ? "Contradicting evidence"
                            : "Supporting evidence"}
                    </span>

                    <small>{evidences.length} SOURCES</small>
                </div>

                {evidences.map((evidence) => (
                    evidence.evidenceOrder >= (userRole?.maxEvidencePerClaim === 0 ? 1000000 : (userRole?.maxEvidencePerClaim ?? 3) + 1) ? (
                        <LockedEvidence
                            key={evidence.evidenceOrder}
                            evidence={evidence}
                            navigate={navigate}
                        />
                    ) : (
                        <Evidence
                          key={evidence.evidenceOrder}
                          order={evidence.evidenceOrder}
                          articleReference={evidence.articleReference}
                          text={evidence.evidence}
                        />
                    )
                ))}

                <p className="ai-caveat">
                    <Icon name="sparkles" size={16} />
                    AI-generated assessment. Review the cited sources and use
                    independent judgement.
                </p>
            </div>
        );
    }

    function LockedEvidence({
        evidence,
        navigate
    }: {
        evidence: ClaimResultEvidence;
        navigate: (p: Page) => void;
    }) {
        return (
            <article className="evidence-card locked">
                <div className="locked-blur">
                    {/* <strong>{evidence.articleReference}</strong> */}
                    <span>Trusted research source</span>
                    {/* <p>{evidence.evidence}</p> */}
                </div>

                <div className="lock-cover">
                    <Icon name="shield" size={18} />
                    <strong>Premium evidence</strong>
                    <button onClick={() => navigate("pricing")}>
                        Unlock
                    </button>
                </div>
            </article>
        );
    }

    function Evidence({
      order,
      articleReference,
      text,
    }: {
      order: number;
      articleReference: string;
      text: string;
    }) {
        const parts = articleReference.split("|");
        const hasPipeFormat = parts.length >= 3;

        const authors = hasPipeFormat ? parts[0].trim() : "";
        const title = hasPipeFormat ? parts[1].trim() : "";
        const rawUrl = hasPipeFormat ? parts.slice(2).join("|").trim() : articleReference.trim();

        const source = (() => {
            if (title) return title;
            try {
                return new URL(rawUrl).hostname.replace(/^www\./, "");
            } catch {
                return rawUrl;
            }
        })();

        return (
            <article className="evidence-card">
                <div>
                    <strong>[{order}] {source}</strong>
                    {rawUrl && (
                        <a
                            href={rawUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            title="Open article source"
                        >
                            <Icon name="external" size={15} />
                        </a>
                    )}
                </div>

                <span>{authors ? authors : rawUrl}</span>

                <p>“{text}”</p>
            </article>
        );
    }


    useEffect(() => {
      if (!inputClaimId) {
          // to go 404
          return;
      }

      let isMounted = true;

      const fetchClaim = async () => {
          try {
              // setIsLoadingClaim(true);
              // setClaimError("");

              const response = await getClaimResult(inputClaimId);
              
              if (isMounted) {
                  setCurrentClaim(response);
              }
          } catch (error) {
              if (isMounted) {
                  
                // to go 404
              }
          } finally {
              // if (isMounted) {
              //     setIsLoadingClaim(false);
              // }
          }
      };

      fetchClaim();

      return () => {
          isMounted = false;
      };
    }, [inputClaimId]);

const score = currentClaim?.trustScore ?? null;

const verdict = score === null || score == 0.5
  ? {
    tone: "",
    label: "NOT AVAILABLE"
  }
  : score < 0.3
    ? {
        tone: "red",
        label: "MOSTLY MISINFORMATION"
    }
    : score < 0.7
        ? {
            tone: "amber",
            label: "PARTIALLY SUPPORTED"
        }
        : {
            tone: "green",
            label: "MOSTLY SUPPORTED"
        };

const uniqueClaims = Array.from(
  new Map(
    (currentClaim?.claim ?? [])
      .filter((item) => item.splitOrder !== -1)
      .map((item) => [item.splitOrder, item])
  ).values()
);

const breakdownClaims: ClaimResultStatement[] =
  (currentClaim as (ClaimResultResponse & { claims?: ClaimResultStatement[] }) | null)
    ?.claims &&
  ((currentClaim as (ClaimResultResponse & { claims?: ClaimResultStatement[] }) | null)
    ?.claims?.length ?? 0) > 0
    ? ((currentClaim as (ClaimResultResponse & { claims?: ClaimResultStatement[] }) | null)
        ?.claims ?? [])
    : uniqueClaims;

const supported = currentClaim?.supportedCount ?? 0;
const misinformation = currentClaim?.misinformationCount ?? 0;
const inconclusive = currentClaim?.inconclusiveCount ?? 0;
const countSum = supported + misinformation + inconclusive;
const totalIdentified = Math.max(
  countSum,
  breakdownClaims.length,
  uniqueClaims.length
);

const verdictMessage =
    totalIdentified === 0
        ? "No verifiable statements were identified."
        : misinformation === 0 && inconclusive === 0
            ? "All assessed statements are supported by the available evidence."
            : supported === 0 && inconclusive === 0
                ? "All assessed statements contain misinformation."
                : supported === 0 && misinformation === 0
                    ? "There is insufficient evidence to confirm or refute the assessed statements."
                    : supported > misinformation
                        ? "Most assessed statements are supported, with some unverified or misleading claims."
                        : supported < misinformation
                            ? "Most assessed statements contain misinformation, with some supported claims."
                            : "The assessment found mixed results across supported, misleading, and inconclusive statements.";

  return (
    <main className="results-layout">
      <HistorySidebar navigate={navigate} active="previous" activeId={inputClaimId} historyItems={historyItems} onHistoryChange={onHistoryChange} userRole={userRole} />

      <section className="document-panel">
        {/* <div className="result-toolbar">
          <div>
            <button onClick={() => navigate("verify")}>‹</button>
            <span>Analysis</span> }
          </div>
          
          <div className="toolbar-actions">
            <button className="outline-icon" onClick={onEdit}>
              <Icon name="document" size={16} /> Edit
            </button>
            {
            <button className="outline-icon">
              <Icon name="external" size={16} /> Share
            </button>
              }
          </div>
        </div> */}
        {currentClaim != null && (
          <div className="document-content">
            <div className="doc-meta">
              <span>ARTICLE ANALYSIS</span>
              <small>Analysed {new Date(currentClaim.generatedDate).toLocaleTimeString("en-SG", {
                day: "numeric",
                month: "short",
                hour: "2-digit",
                minute: "2-digit",
                hour12: true})}</small>
                <button className="outline-icon" onClick={onEdit}>
                    <Icon name="document" size={16} /> Edit
                </button>
            </div>
            <h1>{currentClaim.title}</h1>
            <div className="document-text">
                {currentClaim.claim.map((claim, index) => {
                    const className =
                    claim.credibility === "Misinformation"
                    ? "misinformation"
                    : claim.credibility === "Trusted"
                    ? "supported"
                    : claim.credibility === "Inconclusive" 
                    ? "inconclusive" : "";
                    
                    return (
                        <span key={index}>
                            {claim.splitOrder !== -1 ? (
                                <mark
                                className={className}
                                onClick={() => setSelected(claim.splitOrder)}
                                >
                                    {claim.point}
                                </mark>
                            ) : (
                                claim.point
                            )}
                        </span>
                    );
                })}
            </div>
            <div className="legend">
              <span>
                <i className="green" /> Supported
              </span>
              <span>
                <i className="red" /> Misinformation
              </span>
              <span>
                <i className="gray" /> Insufficient evidence
              </span>
            </div>
            <div className="claims-overview">
              <div>
                <strong>{totalIdentified}</strong>
                <span>Claims identified</span>
              </div>
              <div>
                <strong className="green-text">{supported}</strong>
                <span>Supported</span>
              </div>
              <div>
                <strong className="red-text">{misinformation}</strong>
                <span>Misinformation</span>
              </div>
              <div>
                <strong className="gray-text">{inconclusive}</strong>
                <span>Insufficient evidence</span>
              </div>
            </div>
          </div>
        )}
        {currentClaim == null && (
            <div className="document-content skeleton-content">
                <div className="doc-meta">
                    <span>ARTICLE ANALYSIS</span>
                </div>

                <div className="skeleton skeleton-title" />

                <div className="skeleton-paragraph">
                    <div className="skeleton skeleton-line" />
                    <div className="skeleton skeleton-line" />
                    <div className="skeleton skeleton-line short" />
                </div>

                <div className="skeleton-paragraph">
                    <div className="skeleton skeleton-line" />
                    <div className="skeleton skeleton-line" />
                    <div className="skeleton skeleton-line medium" />
                </div>

                <div className="skeleton-paragraph">
                    <div className="skeleton skeleton-line" />
                    <div className="skeleton skeleton-line short" />
                </div>
            </div>
        )}
      </section>

      <aside className="assessment-panel">
        {currentClaim != null && (
          <div className="assessment-scroll">
            <div className="assessment-header">

              <span>AI assessment</span>
            </div>
            <div className="verdict-card">
              <div className="verdict-top">
                <div className="verdict-icon">
                  <Icon name="shield" size={23} />
                </div>
                <span className={`badge ${verdict.tone}`}>
                    {verdict.label}
                </span>
              </div>
              <h2>{verdictMessage}</h2>
              <p>
                {currentClaim.summary}
              </p>
              <small>
                <Icon name="clock" size={14} /> {currentClaim.sourcesCount} sources reviewed
              </small>
            </div>
            <div className="breakdown-title">
              <span>Claim breakdown</span>
              <strong>{selected === null ? "Select a claim" : `${selected + 1} of ${totalIdentified}`}</strong>
            </div>
            <div className="claim-list" aria-label="Claims identified">
              {breakdownClaims.map((item, idx) => (
                <div className="claim-list-item" key={item.splitOrder ?? idx}>
                  <button
                    className={selected === item.splitOrder ? "selected" : ""}
                    onClick={() =>
                      setSelected((current) =>
                        current === item.splitOrder ? null : item.splitOrder
                      )
                    }
                    aria-expanded={selected === item.splitOrder}
                  >
                    <span
                      className={`status-dot ${
                        item.credibility === "Trusted"
                          ? "green"
                          : item.credibility === "Misinformation"
                            ? "red"
                            : "gray"
                      }`}
                    />
                    <span>
                      <small>CLAIM {idx + 1}</small>
                      <strong>{item.point}</strong>
                    </span>
                    <Icon name="chevron" size={15} />
                  </button>

                  {selected === item.splitOrder && (
                    <ClaimBreakdown split={item} navigate={navigate} />
                  )}
                </div>
              ))}
            </div>
          </div>
        )}    
      
      </aside>
    </main>
  );
}
