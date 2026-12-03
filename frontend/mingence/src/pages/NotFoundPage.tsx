import type { Page } from "../common/types";
import { ContentPage } from "../common/ContentPage";
export function NotFoundPage({ navigate }: { navigate: (p: Page) => void }) {
  return (
    <ContentPage eyebrow="" title="404">
      <p className="lead">
        This page could not be verified.
      </p>
      <div className="contact-box">
        <strong>The page may have moved, the address may be incomplete, or the link may no longer be
          available.</strong>
      </div>
      <button className="outline-btn" onClick={() => navigate("home")}>
        Return home
      </button>
    </ContentPage>
  );
}


