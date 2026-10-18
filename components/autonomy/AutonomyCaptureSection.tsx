import { DeferredMotionMedia } from "@/components/shared/DeferredMotionMedia";

const conditionViews = [
  {
    label: "Night",
    detail: "Low-light camera context with sparse spatial returns.",
    motionSrc: "/media/autonomy/night-fusion.webp",
    posterSrc: "/media/autonomy/night-fusion-poster.webp",
    alt: "Night road research visualization with a camera view beside sparse spatial returns.",
  },
  {
    label: "Evening",
    detail: "The same machine-readable view across changing light.",
    motionSrc: "/media/autonomy/evening-fusion.webp",
    posterSrc: "/media/autonomy/evening-fusion-poster.webp",
    alt: "Evening road research visualization with camera and spatial sensing views.",
  },
  {
    label: "Analysis",
    detail: "Captured observations become aligned tracks and geometry.",
    motionSrc: "/media/autonomy/analysis-fusion.webp",
    posterSrc: "/media/autonomy/analysis-fusion-poster.webp",
    alt: "Analysis interface showing camera imagery, spatial returns, and detected road users.",
  },
] as const;

export function AutonomyCaptureSection() {
  return (
    <section
      className="autonomy-marketing-section autonomy-capture"
      aria-labelledby="autonomy-capture-title"
    >
      <div className="autonomy-marketing-section__intro">
        <p className="eyebrow">Multimodal capture</p>
        <h2 id="autonomy-capture-title">
          Context for people. State for machines.
        </h2>
        <p>
          Camera imagery can support operator review while synchronized spatial
          returns carry geometry and movement into the machine pipeline.
        </p>
      </div>

      <div className="autonomy-capture__pair">
        <figure>
          <DeferredMotionMedia
            posterSrc="/media/autonomy/daylight-returns-poster.webp"
            motionSrc="/media/autonomy/daylight-returns.webp"
            alt="Daylight street scene paired with sparse spatial returns."
            sizes="(max-width: 900px) calc(100vw - 2rem), 29rem"
          />
          <figcaption>
            <span className="mono-label">Same scene / spatial returns</span>
          </figcaption>
        </figure>
        <figure>
          <DeferredMotionMedia
            posterSrc="/media/autonomy/daylight-detections-poster.webp"
            motionSrc="/media/autonomy/daylight-detections.webp"
            alt="The same daylight street scene with tracked road users and vehicles."
            sizes="(max-width: 900px) calc(100vw - 2rem), 29rem"
          />
          <figcaption>
            <span className="mono-label">Same scene / detected movement</span>
          </figcaption>
        </figure>
      </div>

      <div className="autonomy-capture__conditions">
        {conditionViews.map((view) => (
          <figure key={view.label}>
            <DeferredMotionMedia
              posterSrc={view.posterSrc}
              motionSrc={view.motionSrc}
              alt={view.alt}
              sizes="(max-width: 700px) calc(100vw - 2rem), 19rem"
            />
            <figcaption>
              <strong>{view.label}</strong>
              <span>{view.detail}</span>
            </figcaption>
          </figure>
        ))}
      </div>
    </section>
  );
}
