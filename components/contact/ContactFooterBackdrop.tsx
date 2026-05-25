"use client";

import dynamic from "next/dynamic";
import { useEffect, useRef, useState } from "react";

import {
  canUseWebGL,
  prefersDataSaver,
  prefersReducedMotion,
} from "@/lib/performance";

const Radar = dynamic(() => import("./Radar"), { ssr: false });

export function ContactFooterBackdrop() {
  const rootRef = useRef<HTMLDivElement>(null);
  const [shouldLoad, setShouldLoad] = useState(false);
  const [isActive, setIsActive] = useState(false);

  useEffect(() => {
    if (prefersReducedMotion() || prefersDataSaver() || !canUseWebGL()) {
      return;
    }

    const root = rootRef.current;
    if (!root) return;

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry) return;

        if (entry.isIntersecting) {
          setShouldLoad(true);
          setIsActive(true);
          return;
        }

        setIsActive(false);
      },
      { rootMargin: "120px 0px", threshold: 0.08 },
    );

    observer.observe(root);
    return () => observer.disconnect();
  }, []);

  return (
    <div
      ref={rootRef}
      className="contact-footer__backdrop"
      aria-hidden="true"
      data-active={shouldLoad ? "true" : "false"}
    >
      {shouldLoad ? (
        <div className="contact-footer__radar">
          <Radar
            paused={!isActive}
            speed={0.9}
            scale={0.5}
            ringCount={20}
            spokeCount={6}
            ringThickness={0.03}
            spokeThickness={0.01}
            sweepSpeed={2.8}
            sweepWidth={20}
            sweepLobes={1}
            color="#ffffff"
            backgroundColor="#000000"
            falloff={0.8}
            brightness={0.8}
            enableMouseInteraction={false}
            mouseInfluence={0.1}
          />
        </div>
      ) : null}
    </div>
  );
}
