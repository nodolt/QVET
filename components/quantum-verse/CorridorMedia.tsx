"use client";

import Image from "next/image";
import { useEffect, useRef, useState } from "react";

import { siteContent } from "@/content/site-content";
import { prefersDataSaver, prefersReducedMotion } from "@/lib/performance";

type CorridorState = "poster" | "loading" | "playing" | "blocked" | "error";

export function CorridorMedia() {
  const rootRef = useRef<HTMLDivElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const isVisibleRef = useRef(false);
  const sourceAttachedRef = useRef(false);
  const canPlayRef = useRef(false);
  const hasPlayedRef = useRef(false);
  const [mediaState, setMediaState] = useState<CorridorState>("poster");

  useEffect(() => {
    const root = rootRef.current;
    const video = videoRef.current;
    if (!root || !video) return;

    video.muted = true;
    video.defaultMuted = true;

    if (prefersDataSaver() || prefersReducedMotion()) return;

    canPlayRef.current = true;

    const tryPlay = async () => {
      if (
        !canPlayRef.current ||
        !sourceAttachedRef.current ||
        !isVisibleRef.current ||
        document.hidden
      ) {
        return;
      }

      try {
        await video.play();
      } catch {
        if (!hasPlayedRef.current) setMediaState("blocked");
      }
    };

    const attachSource = () => {
      if (sourceAttachedRef.current || !canPlayRef.current) return;
      sourceAttachedRef.current = true;
      video.src = "/corridor-v2.mp4";
      video.load();
    };

    const handleLoadStart = () => setMediaState("loading");
    const handleLoadedData = () => void tryPlay();
    const handlePlaying = () => {
      hasPlayedRef.current = true;
      setMediaState("playing");
    };
    const handleWaiting = () => setMediaState("loading");
    const handleError = () => {
      canPlayRef.current = false;
      setMediaState("error");
    };
    const handleVisibility = () => {
      if (document.hidden) {
        video.pause();
      } else if (isVisibleRef.current) {
        void tryPlay();
      }
    };

    const loadObserver = new IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting) return;
        attachSource();
        loadObserver.disconnect();
      },
      { rootMargin: "320px 0px", threshold: 0 },
    );
    const playObserver = new IntersectionObserver(
      ([entry]) => {
        if (!entry) return;
        isVisibleRef.current = entry.isIntersecting;

        if (entry.isIntersecting && !document.hidden) {
          void tryPlay();
        } else {
          video.pause();
        }
      },
      { threshold: 0.18 },
    );

    video.addEventListener("loadstart", handleLoadStart);
    video.addEventListener("loadeddata", handleLoadedData);
    video.addEventListener("playing", handlePlaying);
    video.addEventListener("waiting", handleWaiting);
    video.addEventListener("stalled", handleWaiting);
    video.addEventListener("error", handleError);
    document.addEventListener("visibilitychange", handleVisibility);
    loadObserver.observe(root);
    playObserver.observe(root);

    return () => {
      canPlayRef.current = false;
      loadObserver.disconnect();
      playObserver.disconnect();
      document.removeEventListener("visibilitychange", handleVisibility);
      video.removeEventListener("loadstart", handleLoadStart);
      video.removeEventListener("loadeddata", handleLoadedData);
      video.removeEventListener("playing", handlePlaying);
      video.removeEventListener("waiting", handleWaiting);
      video.removeEventListener("stalled", handleWaiting);
      video.removeEventListener("error", handleError);
      video.pause();
      video.removeAttribute("src");
      video.load();
    };
  }, []);

  const requestPlayback = () => {
    const video = videoRef.current;
    if (!video) return;
    canPlayRef.current = true;
    void video.play().catch(() => setMediaState("blocked"));
  };

  return (
    <div className="corridor-media" data-state={mediaState} ref={rootRef}>
      <div
        className="corridor-media__viewport"
        role="img"
        aria-label={siteContent.productStatus.prototype.accessibleLabel}
      >
        <Image
          className="corridor-media__poster"
          src="/corridor-poster-v1.webp"
          alt=""
          fill
          sizes="(max-width: 640px) calc(100vw - 2rem), 70vw"
        />
        <video
          ref={videoRef}
          className="corridor-media__video"
          data-state={mediaState}
          autoPlay
          controlsList="nodownload noremoteplayback"
          disablePictureInPicture
          muted
          loop
          playsInline
          preload="none"
          poster="/corridor-poster-v1.webp"
        />
        <div className="corridor-media__veil" />
      </div>

      {mediaState === "blocked" ? (
        <button
          className="corridor-media__play mono-label"
          type="button"
          onClick={requestPlayback}
        >
          Play visualization
        </button>
      ) : null}
    </div>
  );
}
