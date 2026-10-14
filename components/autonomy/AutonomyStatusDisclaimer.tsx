import Link from "next/link";

import { autonomyContent } from "@/content/autonomy-content";

export function AutonomyStatusDisclaimer() {
  const { status } = autonomyContent;

  return (
    <footer
      className="autonomy-marketing-footer"
      id="status"
      aria-labelledby="autonomy-status-title"
    >
      <div className="autonomy-marketing-footer__status">
        <p className="eyebrow">{status.eyebrow}</p>
        <h2 id="autonomy-status-title">{status.headline}</h2>
        <p>{status.body}</p>
      </div>
      <div className="autonomy-marketing-footer__contact">
        <p className="mono-label">Autonomy, fleet, and mapping partnerships</p>
        <a href="mailto:contact@qvet.ai">contact@qvet.ai</a>
        <div>
          <a
            href="https://www.linkedin.com/company/qvetai"
            rel="noreferrer"
            target="_blank"
          >
            LinkedIn
          </a>
          <Link href="/">QVET home</Link>
          <a href="#top">Back to top</a>
        </div>
      </div>
    </footer>
  );
}
