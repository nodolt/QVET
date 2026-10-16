import Image from "next/image";

export function AutonomyCredentials() {
  return (
    <section
      className="autonomy-credentials"
      aria-label="Autonomy experience and partners"
    >
      <div className="autonomy-credentials__metric">
        <strong>15,000+</strong>
        <span>real ride sessions in the mobility AI training foundation</span>
      </div>
      <div className="autonomy-credentials__partner">
        <span className="mono-label">Backed by</span>
        <Image
          src="/media/partners/plug-and-play.png"
          alt="Plug and Play"
          width={392}
          height={88}
        />
      </div>
      <div className="autonomy-credentials__partner">
        <span className="mono-label">Powered by</span>
        <span
          className="autonomy-credentials__mark"
          data-label="Rashi"
          title="Rashi"
        >
          <Image
            src="/media/partners/rashi.svg"
            alt="Rashi"
            width={164}
            height={51}
          />
        </span>
      </div>
    </section>
  );
}
