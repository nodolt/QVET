"use client";

import { useEffect, useRef, useState } from "react";

import { prefersDataSaver, prefersReducedMotion } from "@/lib/performance";

type VideoState = "idle" | "loading" | "playing" | "blocked" | "error";

type DecisionVideoProps = {
  poster: string;
  src: string;
  label: string;
  meta?: string;
};

const decisionVideos = [
  {
    src: "/quantum-decision-queue-v1.mp4",
    poster: "/quantum-decision-queue-v1.webp",
    label: "Vehicle and queue tracking",
    meta: "PCD+TRK",
  },
  {
    src: "/quantum-decision-lanes-v1.mp4",
    poster: "/quantum-decision-lanes-v1.webp",
    label: "Multi-lane traffic-state estimation",
    meta: "PCD+TRK",
  },
] as const;

function DecisionVideo({ poster, src, label, meta }: DecisionVideoProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const sourceAttachedRef = useRef(false);
  const isVisibleRef = useRef(false);
  const canPlayRef = useRef(false);
  const hasPlayedRef = useRef(false);
  const [videoState, setVideoState] = useState<VideoState>("idle");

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
      } catch (error) {
        // Pausing an off-screen clip also rejects play(); only autoplay policy blocks it.
        const isBlocked =
          error instanceof DOMException && error.name === "NotAllowedError";
        if (isBlocked && !hasPlayedRef.current) setVideoState("blocked");
      }
    };

    const attachSource = () => {
      if (sourceAttachedRef.current || !canPlayRef.current) return;
      sourceAttachedRef.current = true;
      video.src = src;
      video.load();
    };

    const handleLoadStart = () => setVideoState("loading");
    const handleLoadedData = () => void tryPlay();
    const handlePlaying = () => {
      hasPlayedRef.current = true;
      setVideoState("playing");
    };
    const handleWaiting = () => setVideoState("loading");
    const handleError = () => {
      canPlayRef.current = false;
      setVideoState("error");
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
      { threshold: 0.25 },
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
  }, [src]);

  const requestPlayback = () => {
    const video = videoRef.current;
    if (!video) return;
    canPlayRef.current = true;
    void video.play().catch(() => setVideoState("blocked"));
  };

  return (
    <div className="quantum-video" data-state={videoState} ref={rootRef}>
      <div className="quantum-video__frame">
        <video
          ref={videoRef}
          autoPlay
          controlsList="nodownload noremoteplayback"
          disablePictureInPicture
          muted
          loop
          playsInline
          preload="none"
          poster={poster}
        />
        {videoState === "blocked" ? (
          <button
            className="quantum-video__play mono-label"
            type="button"
            onClick={requestPlayback}
          >
            Play clip
          </button>
        ) : null}
      </div>
      <p className="quantum-video__label mono-label">
        {label}
        {meta ? <span className="quantum-video__meta">{meta}</span> : null}
      </p>
    </div>
  );
}

export function DecisionVideoStack() {
  return (
    <div className="quantum-video-stack">
      {decisionVideos.map((video) => (
        <DecisionVideo
          key={video.src}
          poster={video.poster}
          src={video.src}
          label={video.label}
          meta={video.meta}
        />
      ))}
    </div>
  );
}
