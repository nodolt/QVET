"use client";

import { useEffect } from "react";

function isProtectedMedia(target: EventTarget | null): boolean {
  return (
    target instanceof HTMLImageElement || target instanceof HTMLVideoElement
  );
}

export function MediaDeterrence() {
  useEffect(() => {
    const preventMediaAction = (event: Event) => {
      if (isProtectedMedia(event.target)) event.preventDefault();
    };

    document.addEventListener("contextmenu", preventMediaAction);
    document.addEventListener("dragstart", preventMediaAction);

    return () => {
      document.removeEventListener("contextmenu", preventMediaAction);
      document.removeEventListener("dragstart", preventMediaAction);
    };
  }, []);

  return null;
}
