"use client";

import { useEffect } from "react";

export function RevealController() {
  useEffect(() => {
    if (
      !("IntersectionObserver" in window) ||
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
      return;
    }

    const pending = new Set(document.querySelectorAll<HTMLElement>(".reveal"));
    let scrollFrame = 0;

    const reveal = (element: HTMLElement) => {
      element.dataset.reveal = "visible";
      pending.delete(element);
      observer.unobserve(element);
    };

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting || entry.boundingClientRect.top < 0) {
            reveal(entry.target as HTMLElement);
          }
        }
      },
      { rootMargin: "0px 0px -5%", threshold: 0.06 },
    );

    for (const element of pending) {
      if (element.getBoundingClientRect().top < window.innerHeight * 0.96) {
        reveal(element);
      } else {
        element.dataset.reveal = "pending";
        observer.observe(element);
      }
    }

    const handleScroll = () => {
      if (scrollFrame || pending.size === 0) return;

      scrollFrame = window.requestAnimationFrame(() => {
        scrollFrame = 0;
        for (const element of pending) {
          if (element.getBoundingClientRect().top < window.innerHeight * 0.96) {
            reveal(element);
          }
        }
      });
    };

    window.addEventListener("scroll", handleScroll, { passive: true });
    return () => {
      observer.disconnect();
      window.removeEventListener("scroll", handleScroll);
      if (scrollFrame) window.cancelAnimationFrame(scrollFrame);
    };
  }, []);

  return null;
}
