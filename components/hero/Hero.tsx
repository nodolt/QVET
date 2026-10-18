"use client";

import Image from "next/image";
import { useEffect, useRef, useState } from "react";

import { siteContent } from "@/content/site-content";
import { prefersDataSaver, prefersReducedMotion } from "@/lib/performance";

type VideoState = "poster" | "loading" | "playing" | "blocked" | "error";

function getHeroVideoSource() {
  return window.matchMedia("(max-width: 767px)").matches
    ? "/hero-section-video-mobile-v1.mp4"
    : "/hero-section-video-desktop-v1.mp4";
}

export function Hero() {
  const heroRef = useRef<HTMLElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const isVisibleRef = useRef(true);
  const canPlayRef = useRef(false);
  const hasPlayedRef = useRef(false);
  const [videoState, setVideoState] = useState<VideoState>("poster");

  useEffect(() => {
    const hero = heroRef.current;
    const video = videoRef.current;
    if (!hero || !video) return;

    video.muted = true;
    video.defaultMuted = true;

    if (prefersDataSaver() || prefersReducedMotion()) {
      video.pause();
      return;
    }

    canPlayRef.current = true;

    const tryPlay = async () => {
      if (!canPlayRef.current || !isVisibleRef.current || document.hidden) {
        return;
      }

      try {
        await video.play();
      } catch {
        if (!hasPlayedRef.current) setVideoState("blocked");
      }
    };

    const handleLoadStart = () => setVideoState("loading");
    const handleLoadedData = () => void tryPlay();
    const handlePlaying = () => {
      hasPlayedRef.current = true;
      setVideoState("playing");
    };
    const handleWaiting = () => {
      if (!hasPlayedRef.current) setVideoState("loading");
    };
    const handleError = () => {
      canPlayRef.current = false;
      setVideoState("error");
    };

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry) return;
        isVisibleRef.current = entry.isIntersecting;

        if (entry.isIntersecting && !document.hidden) {
          void tryPlay();
        } else {
          video.pause();
        }
      },
      { threshold: 0.06 },
    );

    const handleVisibility = () => {
      if (document.hidden) {
        video.pause();
      } else if (isVisibleRef.current) {
        void tryPlay();
      }
    };

    video.addEventListener("loadstart", handleLoadStart);
    video.addEventListener("loadeddata", handleLoadedData);
    video.addEventListener("playing", handlePlaying);
    video.addEventListener("waiting", handleWaiting);
    video.addEventListener("stalled", handleWaiting);
    video.addEventListener("error", handleError);
    observer.observe(hero);
    document.addEventListener("visibilitychange", handleVisibility);
    const sourceTimer = window.setTimeout(() => {
      if (!canPlayRef.current) return;
      video.src = getHeroVideoSource();
      video.load();
    }, 800);

    return () => {
      canPlayRef.current = false;
      window.clearTimeout(sourceTimer);
      observer.disconnect();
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
    void video.play().catch(() => setVideoState("blocked"));
  };

  return (
    <section
      className="hero"
      id="top"
      aria-labelledby="hero-title"
      ref={heroRef}
    >
      <div className="hero__media" aria-hidden="true">
        <Image
          className="hero__poster"
          src="/hero-section-poster.webp"
          alt=""
          fill
          priority
          sizes="100vw"
        />
        <video
          ref={videoRef}
          className="hero__video"
          data-state={videoState}
          autoPlay
          controlsList="nodownload noremoteplayback"
          disablePictureInPicture
          muted
          loop
          playsInline
          preload="none"
          poster="/hero-section-poster.webp"
        />
        <div className="hero__veil" />
      </div>

      <div className="hero__content editorial-grid">
        <p className="hero__eyebrow eyebrow">{siteContent.hero.eyebrow}</p>
        <h1 className="hero__title" id="hero-title">
          {siteContent.hero.headlineLines.map((line) => (
            <span className="hero__title-line" key={line}>
              {line}
            </span>
          ))}
        </h1>
        <div
          className="hero__partner-line"
          aria-label="QVET backing and technology partners"
        >
          {siteContent.hero.partnerGroups.map((group) => (
            <div className="hero__partner-group" key={group.label}>
              <span className="mono-label">{group.label}</span>
              <div className="hero__partner-logos">
                {group.logos.map((logo) => {
                  const showTooltip = logo.name === "Rashi";
                  const showInlineName = logo.name === "Superteam Georgia";

                  return (
                    <span
                      className="hero__partner-mark"
                      data-label={showTooltip ? logo.name : undefined}
                      key={logo.name}
                    >
                      <Image
                        className="hero__partner-logo"
                        data-invert={
                          logo.name === "Plug and Play" || logo.name === "Rashi"
                            ? "true"
                            : undefined
                        }
                        src={logo.src}
                        alt={`${logo.name} logo`}
                        width={logo.width}
                        height={logo.height}
                      />
                      {showInlineName ? (
                        <span className="hero__partner-name">{logo.name}</span>
                      ) : null}
                    </span>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
        <div className="hero__aside">
          <p className="hero__supporting">{siteContent.hero.supporting}</p>
          <div className="hero__actions" aria-label="Explore QVET">
            {siteContent.hero.actions.map((action, index) => (
              <a
                className="hero__action"
                data-primary={index === 0 || undefined}
                href={action.href}
                key={action.href}
              >
                {action.label}
              </a>
            ))}
          </div>
          <div className="hero__network-note">
            <div className="hero__network-marks" aria-label="QVET and Solana">
              <Image
                src="/media/brand/qvet-symbol.png"
                alt=""
                width={30}
                height={30}
                aria-hidden="true"
              />
              <span aria-hidden="true">&times;</span>
              <Image
                src="/solana-logo-mark.svg"
                alt=""
                width={30}
                height={30}
                aria-hidden="true"
              />
            </div>
            <p>{siteContent.hero.networkLine}</p>
          </div>
        </div>
      </div>

      {videoState === "blocked" ? (
        <button
          className="hero__play-control mono-label"
          type="button"
          onClick={requestPlayback}
        >
          Play film
        </button>
      ) : null}
    </section>
  );
}
