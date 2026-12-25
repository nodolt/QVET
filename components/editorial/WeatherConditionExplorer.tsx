"use client";

import { useState } from "react";

import { siteContent } from "@/content/site-content";

import { DeferredMotionMedia } from "../shared/DeferredMotionMedia";

export function WeatherConditionExplorer() {
  const { conditionExplorer } = siteContent.editorial;
  const [activeId, setActiveId] =
    useState<(typeof conditionExplorer.conditions)[number]["id"]>("degraded");
  const activeCondition =
    conditionExplorer.conditions.find(
      (condition) => condition.id === activeId,
    ) ?? conditionExplorer.conditions[1];

  return (
    <section
      className="condition-explorer"
      aria-labelledby="condition-explorer-title"
    >
      <div className="condition-explorer__header section-split">
        <div>
          <h3 className="eyebrow" id="condition-explorer-title">
            {conditionExplorer.eyebrow}
          </h3>
          <p>{conditionExplorer.introduction}</p>
        </div>
        <div
          className="condition-explorer__controls"
          role="group"
          aria-label="Select a visibility condition"
        >
          {conditionExplorer.conditions.map((condition) => (
            <button
              className="condition-explorer__button"
              type="button"
              aria-controls="condition-explorer-panel"
              aria-pressed={condition.id === activeId}
              onClick={() => setActiveId(condition.id)}
              key={condition.id}
            >
              {condition.label}
            </button>
          ))}
        </div>
      </div>

      <div
        className="condition-explorer__media"
        data-count={activeCondition.media.length}
        id="condition-explorer-panel"
        aria-live="polite"
      >
        {activeCondition.media.map((media) => (
          <figure key={media.motionSrc}>
            <DeferredMotionMedia
              posterSrc={media.posterSrc}
              motionSrc={media.motionSrc}
              alt={media.alt}
              sizes={
                activeCondition.media.length === 1
                  ? "(max-width: 1439px) 100vw, 82.5rem"
                  : "(max-width: 767px) 100vw, 40rem"
              }
            />
            <figcaption className="mono-label">{media.label}</figcaption>
          </figure>
        ))}
      </div>
    </section>
  );
}
