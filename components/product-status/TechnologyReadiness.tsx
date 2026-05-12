"use client";

import { useState } from "react";

import { siteContent } from "@/content/site-content";

function stepMark(status: string) {
  if (status === "current") return "Current";
  if (status === "next") return "Next";
  if (status === "target") return "Target";
  return null;
}

function TrlPin({ level }: { level: number }) {
  return (
    <span className="trl-track__pin">
      <svg
        className="trl-track__pin-svg"
        viewBox="0 0 40 48"
        aria-hidden="true"
        focusable="false"
      >
        <path d="M20 1.5c9.113 0 16.5 7.387 16.5 16.5 0 10.125-16.5 28.5-16.5 28.5S3.5 28.125 3.5 18C3.5 8.887 10.887 1.5 20 1.5Z" />
      </svg>
      <span className="trl-track__digit">{level}</span>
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
      <div className="trl-readiness__panel">
        <div className="trl-readiness__track-zone">
          <p className="trl-readiness__intro">{productStatus.readinessIntro}</p>

          <div
            className="trl-track"
            aria-label="Technology readiness levels 1 through 9"
          >
            <div className="trl-track__scroll">
              <div className="trl-track__frame">
                <div className="trl-track__rail" aria-hidden="true">
                  <span className="trl-track__rail-base" />
                  <span className="trl-track__rail-progress" />
                  <span className="trl-track__rail-advance" />
                </div>

                <ol className="trl-track__steps">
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
                          <span className="trl-track__node-shell">
                            <span
                              className="trl-track__marker"
                              data-active={isActive || undefined}
                            >
                              {isActive ? (
                                <TrlPin level={level.level} />
                              ) : (
                                <span className="trl-track__node">
                                  <span className="trl-track__digit">
                                    {level.level}
                                  </span>
                                </span>
                              )}
                            </span>
                          </span>
                          <span
                            className="trl-track__mark-slot"
                            aria-hidden={mark ? undefined : true}
                          >
                            {mark ? (
                              <span className="trl-track__mark mono-label">
                                {mark}
                              </span>
                            ) : null}
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ol>
              </div>
            </div>
          </div>
        </div>

        <div
          className="trl-readiness__detail"
          id="trl-readiness-detail"
          data-status={active.status}
          aria-live="polite"
        >
          <div className="trl-readiness__detail-head">
            <p className="trl-readiness__detail-level mono-label">
              TRL {active.level}
            </p>
            {activeMark ? (
              <p className="trl-readiness__detail-mark mono-label">
                {activeMark}
              </p>
            ) : null}
          </div>
          <h3>{active.title}</h3>
          <p className="trl-readiness__summary">{active.summary}</p>
          <p className="trl-readiness__context">{active.qvetContext}</p>
        </div>
      </div>
    </div>
  );
}
