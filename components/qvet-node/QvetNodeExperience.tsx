"use client";

import dynamic from "next/dynamic";
import Image from "next/image";
import {
  Component,
  type ErrorInfo,
  type ReactNode,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";

import { siteContent } from "@/content/site-content";
import {
  radarFeedStatusLabel,
  useLiveRadarFeed,
} from "@/components/shared/useLiveRadarFeed";
import {
  canUseWebGL,
  prefersDataSaver,
  prefersReducedMotion,
} from "@/lib/performance";

const QvetNodeScene = dynamic(
  () => import("./QvetNodeScene").then((module) => module.QvetNodeScene),
  {
    ssr: false,
    loading: () => (
      <div className="node-experience__loading" role="status">
        <span />
        {siteContent.systemOverview.model.loading}
      </div>
    ),
  },
);

type SceneCommand = {
  action: "left" | "right" | "zoomIn" | "zoomOut" | "reset";
  nonce: number;
};

class ModelErrorBoundary extends Component<
  { children: ReactNode; onError: () => void },
  { failed: boolean }
> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error("QVET Node model failed to load", error, errorInfo);
    this.props.onError();
  }

  render() {
    if (this.state.failed) return <ProductFallback />;
    return this.props.children;
  }
}

function ProductFallback({ showStatus = true }: { showStatus?: boolean }) {
  return (
    <div
      className="node-experience__fallback"
      role="img"
      aria-label="Static view of the QVET Node"
    >
      <Image
        src="/qvet-node-poster-v1.webp"
        alt=""
        fill
        sizes="(max-width: 767px) 100vw, 70vw"
        priority={false}
      />
      {showStatus ? (
        <p>{siteContent.systemOverview.model.unavailable}</p>
      ) : null}
    </div>
  );
}

export function QvetNodeExperience() {
  const rootRef = useRef<HTMLDivElement>(null);
  const intersectsRef = useRef(false);
  const [shouldLoad, setShouldLoad] = useState(false);
  const [isVisible, setIsVisible] = useState(false);
  const [unsupported, setUnsupported] = useState(false);
  const [hasFailed, setHasFailed] = useState(false);
  const [isReady, setIsReady] = useState(false);
  const [cameraDistance, setCameraDistance] = useState<number | null>(null);
  const [liveFeedRequested, setLiveFeedRequested] = useState(false);
  const [tier, setTier] = useState<"desktop" | "mobile">("desktop");
  const [command, setCommand] = useState<SceneCommand>({
    action: "reset",
    nonce: 0,
  });
  const { snapshot, status: radarFeedStatus } =
    useLiveRadarFeed(liveFeedRequested);

  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry) return;
        intersectsRef.current = entry.isIntersecting;
        setIsVisible(entry.isIntersecting && !document.hidden);

        if (!entry.isIntersecting || shouldLoad) return;

        if (!canUseWebGL() || prefersReducedMotion() || prefersDataSaver()) {
          setUnsupported(true);
          observer.disconnect();
          return;
        }

        setTier(window.innerWidth < 768 ? "mobile" : "desktop");
        setShouldLoad(true);
      },
      { rootMargin: "400px 0px", threshold: 0.01 },
    );

    const handleVisibility = () =>
      setIsVisible(intersectsRef.current && !document.hidden);

    observer.observe(root);
    document.addEventListener("visibilitychange", handleVisibility);
    return () => {
      observer.disconnect();
      document.removeEventListener("visibilitychange", handleVisibility);
    };
  }, [shouldLoad]);

  const sendCommand = (action: SceneCommand["action"]) => {
    setCommand((current) => ({ action, nonce: current.nonce + 1 }));
  };
  const handleCameraDistanceChange = useCallback(
    (distance: number) => setCameraDistance(distance),
    [],
  );

  return (
    <div
      className="node-experience"
      data-state={
        unsupported
          ? "unsupported"
          : hasFailed
            ? "failed"
            : isReady
              ? "ready"
              : shouldLoad
                ? "loading"
                : "idle"
      }
      data-ready={isReady || undefined}
      data-camera-distance={cameraDistance?.toFixed(4)}
      ref={rootRef}
    >
      <div className="node-experience__frame">
        <p className="node-experience__caption mono-label">
          {siteContent.systemOverview.model.caption}
        </p>
        {!isReady || unsupported || hasFailed ? (
          <ProductFallback showStatus={unsupported || hasFailed} />
        ) : null}

        {shouldLoad && !unsupported && !hasFailed ? (
          <ModelErrorBoundary onError={() => setHasFailed(true)}>
            <QvetNodeScene
              isVisible={isVisible}
              command={command}
              tier={tier}
              onCameraDistanceChange={handleCameraDistanceChange}
              onFailure={() => setHasFailed(true)}
              onReady={() => setIsReady(true)}
              radarTargets={snapshot.targets}
            />
          </ModelErrorBoundary>
        ) : null}
      </div>

      {shouldLoad && !unsupported && !hasFailed ? (
        <div className="node-experience__controls">
          <div className="node-experience__feed-control">
            <button
              type="button"
              aria-pressed={liveFeedRequested}
              onClick={() => setLiveFeedRequested((current) => !current)}
            >
              Live Radar Feed
            </button>
            <span aria-live="polite">
              {radarFeedStatusLabel(radarFeedStatus)}
            </span>
          </div>
          <p>{siteContent.systemOverview.model.interactionHint}</p>
          <div role="group" aria-label="QVET Node view controls">
            <button
              type="button"
              onClick={() => sendCommand("left")}
              aria-label="Rotate QVET Node left"
            >
              ←
            </button>
            <button
              type="button"
              onClick={() => sendCommand("zoomOut")}
              aria-label="Zoom out from QVET Node"
            >
              −
            </button>
            <button
              type="button"
              onClick={() => sendCommand("reset")}
              aria-label="Reset QVET Node view"
            >
              Reset
            </button>
            <button
              type="button"
              onClick={() => sendCommand("zoomIn")}
              aria-label="Zoom in on QVET Node"
            >
              +
            </button>
            <button
              type="button"
              onClick={() => sendCommand("right")}
              aria-label="Rotate QVET Node right"
            >
              →
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
