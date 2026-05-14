type ImpactMapAsset = {
  desktop: ImageSource;
  mobile: ImageSource;
};

type ImageSource = {
  avif: string;
  fallback: string;
  height: number;
  webp: string;
  width: number;
};

type ImpactMapFigureProps = {
  alt: string;
  assets: ImpactMapAsset;
  captionId: string;
  label: string;
  detail: string;
};

const DESKTOP_MEDIA = "(min-width: 1025px)";

export function ImpactMapFigure({
  alt,
  assets,
  captionId,
  label,
  detail,
}: ImpactMapFigureProps) {
  return (
    <figure className="impact-proof__map" aria-labelledby={captionId}>
      <picture className="impact-proof__map-image">
        <source
          media={DESKTOP_MEDIA}
          srcSet={assets.desktop.avif}
          type="image/avif"
        />
        <source
          media={DESKTOP_MEDIA}
          srcSet={assets.desktop.webp}
          type="image/webp"
        />
        <source srcSet={assets.mobile.avif} type="image/avif" />
        <source srcSet={assets.mobile.webp} type="image/webp" />
        <img
          src={assets.mobile.fallback}
          alt={alt}
          width={assets.mobile.width}
          height={assets.mobile.height}
          loading="lazy"
          decoding="async"
          className="impact-proof__map-photo"
        />
      </picture>
      <figcaption id={captionId}>
        <strong>{label}</strong>
        <span>{detail}</span>
      </figcaption>
    </figure>
  );
}

export const impactMapAssets = {
  without: {
    desktop: {
      avif: "/without-qvet-desktop-v1.avif",
      fallback: "/without-qvet-desktop.jpg",
      height: 936,
      webp: "/without-qvet-desktop-v1.webp",
      width: 1248,
    },
    mobile: {
      avif: "/without-qvet-tablet-mobile-v1.avif",
      fallback: "/without-qvet-tablet-mobile.jpg",
      height: 757,
      webp: "/without-qvet-tablet-mobile-v1.webp",
      width: 1210,
    },
  },
  with: {
    desktop: {
      avif: "/with-qvet-desktop-v1.avif",
      fallback: "/with-qvet-desktop.jpg",
      height: 936,
      webp: "/with-qvet-desktop-v1.webp",
      width: 1248,
    },
    mobile: {
      avif: "/with-qvet-tablet-mobile-v1.avif",
      fallback: "/with-qvet-tablet-mobile.jpg",
      height: 756,
      webp: "/with-qvet-tablet-mobile-v1.webp",
      width: 1209,
    },
  },
} as const;
