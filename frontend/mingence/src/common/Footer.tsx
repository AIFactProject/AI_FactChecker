import type { Page } from "./types";
import { Logo } from "./Logo";
import type { RoleItem } from "../models/roleModel";
export function Footer({ 
  navigate, 
  landing = false,
  userRole
}: { 
  navigate: (p: Page) => void; 
  landing?: boolean;
  userRole: RoleItem | null;
}) {
  return (
    <footer className={landing ? "home-footer" : ""}>
      <div className="footer-inner">
        <div>
          <Logo onClick={() => navigate("home")} />
          <p>
            Clearer information.
            <br />
            More informed decisions.
          </p>
        </div>
        <div className="footer-links">
          <div>
            <strong>Product</strong>
            <button onClick={() => navigate(userRole == null ? "register" : "verify")}>Verify a claim</button>
            <button onClick={() => navigate("pricing")}>Pricing</button>
          </div>
          <div>
            <strong>Company</strong>
            <button onClick={() => navigate("about")}>About</button>
            <button onClick={() => navigate("contact")}>Contact</button>
          </div>
          <div>
            <strong>Legal</strong>
            <button onClick={() => navigate("privacy")}>Privacy policy</button>
            <button onClick={() => navigate("terms")}>Terms of use</button>
          </div>
        </div>
      </div>
      <div className="footer-bottom">
        <span>© 2026 Mingence. All rights reserved.</span>
        <span>Built for clarity and responsible use of AI.</span>
      </div>
    </footer>
  );
}