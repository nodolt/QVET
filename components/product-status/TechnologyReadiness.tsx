"use client";

import { useState } from "react";

import { siteContent } from "@/content/site-content";

function stepMark(status: string) {
  if (status === "current") return "Reached";
  if (status === "next") return "Next";
  if (status === "target") return "Target";
  return null;
}

function TrlPin({ level }: { level: number }) {
  return (
    <span className="trl-track__pin">
      <svg viewBox="0 0 40 48" aria-hidden="true" focusable="false">
        <path d="M20 1.5c9.113 0 16.5 7.387 16.5 16.5 0 10.125-16.5 28.5-16.5 28.5S3.5 28.125 3.5 18C3.5 8.887 10.887 1.5 20 1.5Z" />
      </svg>
      <span>{level}</span>
    </span>
  );
}

export function TechnologyReadiness() {
  const { productStatus } = siteContent;
  const defaultLevel = productStatus.currentTrl;
  const [activeLevel, setActiveLevel] = useState<number>(defaultLevel);

  const active =
    productStatus.trlLevels.find((level) => level.level === activeLevel) ??
    productStatus.trlLevels.find((level) => level.level === defaultLevel)!;

  const activeMark = stepMark(active.status);

  return (
    <div className="trl-readiness">
      <p className="trl-readiness__intro">{productStatus.readinessIntro}</p>

      <ol
        className="trl-track"
        role="list"
        aria-label="Technology readiness levels 1 through 9"
      >
        {productStatus.trlLevels.map((level) => {
          const isActive = level.level === activeLevel;
          const mark = stepMark(level.status);

          return (
            <li
              key={level.level}
              className="trl-track__step"
              data-active={isActive || undefined}
              data-status={level.status}
            >
              <button
                type="button"
                className="trl-track__trigger"
                aria-pressed={isActive}
                aria-controls="trl-readiness-detail"
                onMouseEnter={() => setActiveLevel(level.level)}
                onFocus={() => setActiveLevel(level.level)}
                onClick={() => setActiveLevel(level.level)}
              >
                {isActive ? (
                  <TrlPin level={level.level} />
                ) : (
                  <span className="trl-track__node">{level.level}</span>
                )}
                {mark ? (
                  <span className="trl-track__mark mono-label">{mark}</span>
                ) : null}
              </button>
            </li>
          );
        })}
      </ol>

      <div
        className="trl-readiness__detail"
        id="trl-readiness-detail"
        aria-live="polite"
      >
        <div className="trl-readiness__detail-title">
          <div className="trl-readiness__detail-head mono-label">
            <p>TRL {active.level}</p>
            {activeMark ? <p>{activeMark}</p> : null}
          </div>
          <h3>{active.title}</h3>
        </div>
        <div className="trl-readiness__detail-text">
          <p>{active.summary}</p>
          <p className="trl-readiness__context">{active.qvetContext}</p>
        </div>
      </div>
    </div>
  );
}
