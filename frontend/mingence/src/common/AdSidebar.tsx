import { useEffect, useState } from "react";
import { Icon } from "./Icon";
import { getRandomAds } from "./Advertisment"
import type { AdCreative } from "./Advertisment"

export function AdSidebar({ compact = false }: { compact?: boolean }) {
  const [ads] = useState(() => getRandomAds(3));

  return (
    <aside className={compact ? "ad-sidebar compact" : "ad-sidebar"}>
      <span className="ad-label">ADVERTISEMENT</span>
      <div className="ad-stack">
        {ads.map((ad, index) => (
          <div className="ad-card" key={`${index}-${ad.title}`}>
            <div className={`ad-visual ${ad.tone}`}>
              <img src={ad.image} alt={ad.title} />
            </div>
            <small>{ad.kicker}</small>
            <h3>{ad.title}</h3>
            <p>{ad.text}</p>
            <button onClick={() =>
                window.open(
                  ad.url,
                  "_blank",
                  "noopener,noreferrer"
                )
              }>
              Learn more <Icon name="external" size={14} />
            </button>
            <span className="ad-provider">{ad.reportedBy}</span>
          </div>
        ))}
      </div>
      <div className="ad-support">
        <Icon name="shield" size={18} />
        <p>
          <strong>Why am I seeing ads?</strong>Ads help support our operating costs and enable
          Mingence to offer fact-checking tools for free.
        </p>
      </div>
    </aside>
  );
}
