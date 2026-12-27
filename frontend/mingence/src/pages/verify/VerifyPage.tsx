import { useEffect, useState } from "react";
import type { Page } from "../../common/types";
import { Icon } from "../../common/Icon";
import { AdSidebar } from "../../common/AdSidebar";
import { HistorySidebar } from "../../common/HistorySidebar";
import type { HistoryItem } from "../../models/resultModel";
import { submitClaim, getAnalysisStatus, getAnalysis, articleClaim } from "../../api/request/analysisApi";
import { getClaimArticle } from "../../api/request/resultApi";
import type { AnalysisStatus } from "../../models/analysisModel";
import { ConfirmationModal } from "../../common/ConfirmationModal";
import mingenceLogo from "../../assets/mingence-logo.svg";
import type { RoleItem } from "../../models/roleModel";
import type { AnalysisField } from "../../models/analysisFieldModel";
import { getAnalysisFields } from "../../api/request/analysisFieldApi";
import Tesseract from "tesseract.js";
import { getRandomAds } from "../../common/Advertisment";
import type { AdCreative } from "../../common/Advertisment";
import * as pdfjsLib from "pdfjs-dist";
import pdfWorker from "pdfjs-dist/build/pdf.worker.min.mjs?url";

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorker;

const STATUS_PROGRESS: Record<AnalysisStatus, number> = {
  "Pending": 5,
  "Processing Claim": 25,
  "Gathering Evidences": 55,
  "Formating Analysis": 80,
  "Completed": 100,
  "Failed": 0,
};

const STATUS_LABELS: Record<AnalysisStatus, string> = {
  "Pending": "Waiting for analysis...",
  "Processing Claim": "Identifying claims...",
  "Gathering Evidences": "Retrieving trusted evidence...",
  "Formating Analysis": "Preparing your assessment...",
  "Completed": "Analysis completed!",
  "Failed": "Analysis failed.",
};

const delay = (ms: number) =>
  new Promise<void>((resolve) => window.setTimeout(resolve, ms));

export function VerifyPage({
  inputClaimId,
  onComplete,
  navigate,
  historyItems,
  onHistoryChange,
  userRole,
}: {
  inputClaimId: string | null;
  onComplete: (text: string) => void;
  navigate: (p: Page) => void;
  historyItems: HistoryItem[] | null;
  onHistoryChange: (items: HistoryItem[]) => void;
  userRole: RoleItem | null;
}) {
  const [claim, setClaim] = useState("");
  const [claimId, setClaimId] = useState(inputClaimId);
  const [isLoadingClaim, setIsLoadingClaim] = useState(false);
  const [claimError, setClaimError] = useState("");
  const [urlOpen, setUrlOpen] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [progress, setProgress] = useState(0);
  const [confirmAnalysis, setConfirmAnalysis] = useState(false);
  const [currentStatus, setCurrentStatus] = useState<AnalysisStatus>("Pending");
  const [analysisFields, setAnalysisFields] = useState<AnalysisField[]>([]);
  const [selectedFieldId, setSelectedFieldId] = useState("");
  const [isLoadingFields, setIsLoadingFields] = useState(true);
  const [isExtractingImage, setIsExtractingImage] = useState(false);
  const [isExtractingPdf, setIsExtractingPdf] = useState(false);
  const [extractionError, setExtractionError] = useState("");
  const [articleUrl, setArticleUrl] = useState("");
  const [isExtractingUrl, setIsExtractingUrl] = useState(false);

  const ads = getRandomAds(1)[0];
  const wordLimit = 1500;

  const roleTitle = (userRole?.title || "").trim().toLowerCase();
  const canUsePdfInput = roleTitle === "premium";

  useEffect(() => {
    let isMounted = true;

    const fetchFields = async () => {
      try {
        setIsLoadingFields(true);

        const response = await getAnalysisFields();

        if (isMounted) {
          setAnalysisFields(response.analysisFields);

          if (!claimId && response.analysisFields.length > 0) {
            setSelectedFieldId(response.analysisFields[0].id);
          }
        }
      } catch (error) {
        console.error("Failed to retrieve analysis fields:", error);
      } finally {
        if (isMounted) {
          setIsLoadingFields(false);
        }
      }
    };

    fetchFields();

    return () => {
      isMounted = false;
    };
  }, []);

  useEffect(() => {
    if (!claimId) {
      setClaim("");
      setClaimError("");
      return;
    }

    let isMounted = true;

    const fetchClaim = async () => {
      try {
        setIsLoadingClaim(true);
        setClaimError("");

        const response = await getClaimArticle(claimId);

        if (isMounted) {
          setClaim(response.article);

          if (response.analysisFieldId) {
            setSelectedFieldId(response.analysisFieldId);
          }
        }
      } catch (error) {
        if (isMounted) {
          setClaimError(
            error instanceof Error
              ? error.message
              : "Failed to retrieve article."
          );
        }
      } finally {
        if (isMounted) {
          setIsLoadingClaim(false);
        }
      }
    };

    fetchClaim();

    return () => {
      isMounted = false;
    };
  }, [claimId]);

  const handleAnalyse = async () => {
    if (!claim.trim() || processing) return;

    setProcessing(true);
    setProgress(STATUS_PROGRESS["Pending"]);
    setCurrentStatus("Pending");

    try {
      const submission = await submitClaim({
        claim: claim.trim(),
        field_id: selectedFieldId ?? "0a0639a0-7be6-4778-a584-85097bcae3b7",
        old_ref_id: claimId,
      });

      const analysisId = submission.analysisId;

      setClaimId(submission.inputClaimId);

      while (true) {
        await delay(2000);

        const statusResult = await getAnalysisStatus(analysisId);
        const status = statusResult.status;

        setCurrentStatus(status);
        setProgress(STATUS_PROGRESS[status]);

        if (status === "Completed") {
          await getAnalysis(analysisId);
          onComplete(submission.inputClaimId);
          break;
        }

        if (status === "Failed") {
          console.error("Analysis failed:", analysisId);
          break;
        }
      }
    } catch (error) {
      console.error("Error during analysis:", error);
    } finally {
      setProcessing(false);
    }
  };

  const handleImageUpload = async (
    event: React.ChangeEvent<HTMLInputElement>
  ) => {
    const file = event.target.files?.[0];
    if (!file) return;

    if (file.size > 10 * 1024 * 1024) {
      setExtractionError("Image must not exceed 10 MB.");
      event.target.value = "";
      return;
    }

    setIsExtractingImage(true);
    setExtractionError("");

    try {
      const result = await Tesseract.recognize(file, "eng");
      const extractedText = result.data.text.trim();

      if (!extractedText) {
        setExtractionError("No readable text found.");
        return;
      }

      setClaim(extractedText.slice(0, wordLimit));
    } catch (error) {
      console.error("OCR failed:", error);
      setExtractionError("Failed to extract text from image.");
    } finally {
      setIsExtractingImage(false);
      event.target.value = "";
    }
  };

  const handlePdfUpload = async (
    event: React.ChangeEvent<HTMLInputElement>
  ) => {
    if (!canUsePdfInput) {
      event.target.value = "";
      return;
    }

    const file = event.target.files?.[0];
    if (!file) return;

    if (file.size > 10 * 1024 * 1024) {
      setExtractionError("PDF must not exceed 10 MB.");
      event.target.value = "";
      return;
    }

    setIsExtractingPdf(true);
    setExtractionError("");

    try {
      const buffer = await file.arrayBuffer();
      const loadingTask = pdfjsLib.getDocument({ data: buffer });
      const pdf = await loadingTask.promise;

      let fullText = "";

      for (let pageNum = 1; pageNum <= pdf.numPages; pageNum++) {
        const page = await pdf.getPage(pageNum);
        const content = await page.getTextContent();

        const strings = content.items
          .map((item: any) => ("str" in item ? item.str : ""))
          .join(" ");

        fullText += strings + "\n";

        if (fullText.length >= wordLimit) {
          break;
        }
      }

      const extractedText = fullText.trim();

      if (!extractedText) {
        setExtractionError("No readable text found in PDF.");
        return;
      }

      setClaim(extractedText.slice(0, wordLimit));
    } catch (error) {
      console.error("PDF extraction failed:", error);
      setExtractionError("Failed to extract text from PDF.");
    } finally {
      setIsExtractingPdf(false);
      event.target.value = "";
    }
  };

  const handleUrlImport = async () => {
    if (!articleUrl.trim() || isExtractingUrl) return;

    setIsExtractingUrl(true);
    setExtractionError("");

    try {
      const response = await articleClaim(articleUrl.trim());
      setClaim(response.claim.slice(0, wordLimit));
    } catch (error: any) {
      console.error("Article extraction failed:", error);

      setExtractionError(
        error.response?.data?.detail ||
          "Unable to retrieve article from this URL."
      );
    } finally {
      setIsExtractingUrl(false);
    }
  };

  const isBusy =
    processing ||
    isLoadingClaim ||
    isExtractingImage ||
    isExtractingPdf ||
    isExtractingUrl;

  return (
    <main className="verify-workspace">
      <HistorySidebar
        navigate={navigate}
        active={inputClaimId ? "previous" : "new"}
        activeId={inputClaimId}
        historyItems={historyItems}
        onHistoryChange={onHistoryChange}
        userRole={userRole}
      />
      <section className="app-bg verify-page">
        <div className="verify-shell">
          <div className="verify-heading">
            <span className="section-label">NEW VERIFICATION</span>
            <h1>What would you like to verify?</h1>
            <p>
              Submit content and Mingence will analyse it against reliable, relevant
              evidence.
            </p>
          </div>
          <div className="verify-card">
            <div className="input-heading">
              <span>
                <strong>
                  Enter one statement you want Mingence to investigate.
                </strong>
              </span>
            </div>

            <div className="quick-inputs">
              <button onClick={() => setUrlOpen(!urlOpen)}>
                <Icon name="link" />{" "}
                <span>
                  <strong>Enter a URL</strong>
                  <small>Analyse a web page or article</small>
                </span>
                <Icon name="chevron" size={18} />
              </button>

              <label>
                <Icon name="camera" />
                <span>
                  <strong>Upload an image</strong>
                  <small>JPG, PNG or WEBP, up to 10 MB</small>
                </span>
                <input
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  onChange={handleImageUpload}
                  disabled={processing || isExtractingImage}
                />
                <Icon name="chevron" size={18} />
              </label>

              {canUsePdfInput && (
                <label>
                  <Icon name="document" />
                  <span>
                    <strong>Upload a PDF</strong>
                    <small>PDF, up to 10 MB</small>
                  </span>
                  <input
                    type="file"
                    accept="application/pdf"
                    onChange={handlePdfUpload}
                    disabled={processing || isExtractingPdf}
                  />
                  <Icon name="chevron" size={18} />
                </label>
              )}
            </div>

            {urlOpen && (
              <div className="url-row">
                <Icon name="link" size={18} />
                <input
                  autoFocus
                  type="url"
                  value={articleUrl}
                  onChange={(e) => setArticleUrl(e.target.value)}
                  placeholder="https://example.com/article"
                  disabled={isExtractingUrl || processing}
                />

                <button
                  onClick={handleUrlImport}
                  disabled={!articleUrl.trim() || isExtractingUrl || processing}
                >
                  {isExtractingUrl ? "Importing..." : "Import"}
                </button>
              </div>
            )}

            {extractionError && (
              <p className="claim-error">{extractionError}</p>
            )}

            <div className="or">
              <span>or enter content below</span>
            </div>

            <div className="text-entry">
              <div className="text-entry-heading">
                <label htmlFor="claim-input">Statement or claim</label>
                <select
                  value={selectedFieldId}
                  onChange={(e) => setSelectedFieldId(e.target.value)}
                  aria-label="Claim category"
                  disabled={isLoadingFields || analysisFields.length === 0}
                >
                  {analysisFields.map((field) => (
                    <option key={field.id} value={field.id}>
                      {field.description}
                    </option>
                  ))}
                </select>
              </div>

              <textarea
                id="claim-input"
                value={claim}
                onChange={(e) => setClaim(e.target.value)}
                maxLength={wordLimit}
                placeholder={
                  isBusy
                    ? "Loading article..."
                    : "Enter the article you want to verify..."
                }
                disabled={isBusy}
              />

              {isLoadingClaim ? (
                <div className="claim-input-loading">
                  <i />
                  <span>Loading analysis...</span>
                </div>
              ) : (
                <span>
                  {claim.length} / {wordLimit}
                </span>
              )}
            </div>

            <div className="verify-footer">
              <p>
                <Icon name="shield" size={17} /> Your submission is private and
                handled securely.
              </p>
              <button
                className="primary-btn"
                disabled={
                  !claim.trim() ||
                  isBusy ||
                  (claimId == null &&
                    userRole != null &&
                    historyItems != null &&
                    userRole.maxStoredClaim != 0 &&
                    userRole.maxStoredClaim <= historyItems.length)
                }
                onClick={claimId ? () => setConfirmAnalysis(true) : handleAnalyse}
              >
                {processing ? "Analysing..." : "Analyse content"}{" "}
                {!processing && <Icon name="arrow" size={18} />}
              </button>
            </div>
          </div>

          <div className="verify-notice">
            <Icon name="bolt" size={19} />
            <div>
              <strong>How Mingence assesses content</strong>
              <p>
                Results are generated using AI and evidence retrieval. They
                support critical thinking but should not replace professional
                advice or independent research.
              </p>
            </div>
          </div>
        </div>
      </section>

      {(userRole == null || userRole?.sideAds) && <AdSidebar compact />}

      {confirmAnalysis && (
        <ConfirmationModal
          title="Analyse this claim?"
          message="It will remove any existing analysis of the current claim."
          confirmLabel="Continue analysis"
          onCancel={() => setConfirmAnalysis(false)}
          onConfirm={() => {
            setConfirmAnalysis(false);
            handleAnalyse();
          }}
        />
      )}

      {processing && (
        <div className="loading-overlay">
          <div className="loading-dialog">
            <span className="ad-label">
              {userRole == null || userRole.analysisAds
                ? "ADVERTISEMENT"
                : "Analysis"}
            </span>

            {(userRole == null || userRole.analysisAds) && (
              <div className="loading-ad">
                <img
                  src={ads.image}
                  style={{
                    width: "80px",
                    height: "auto",
                    display: "block",
                    margin: "0 auto",
                  }}
                />
                <small>{ads.kicker}</small>
                <h3>{ads.title}</h3>
                <p>{ads.text}</p>
                <button
                  onClick={() =>
                    window.open(ads.url, "_blank", "noopener,noreferrer")
                  }
                >
                  Learn more
                </button>
                <span className="ad-provider">{ads.reportedBy}</span>
              </div>
            )}

            <div className="processing">
              <div className="processing-top">
                <span>
                  <Icon name="sparkles" size={17} />{" "}
                  {progress < 36
                    ? "Identifying claims..."
                    : progress < 72
                      ? "Retrieving trusted evidence..."
                      : "Preparing your assessment..."}
                </span>
                <strong>{progress}%</strong>
              </div>
              <div className="progress-track">
                <i style={{ width: `${progress}%` }} />
              </div>
            </div>
          </div>
        </div>
      )}
    </main>
  );
}
