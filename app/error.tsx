"use client";

import Link from "next/link";
import { useEffect } from "react";

export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("QVET console render error", error);
  }, [error]);

  return (
    <main className="error-page">
      <p className="eyebrow">QVET / System notice</p>
      <h1>This view could not be prepared.</h1>
      <p>
        The console encountered a temporary error. Reload this view or return to
        the start.
      </p>
      <div className="error-page__actions">
        <button type="button" onClick={reset}>
          Try again
        </button>
        <Link href="/">Return home</Link>
      </div>
    </main>
  );
}
