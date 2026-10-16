type SpecIconProps = {
  id: string;
};

function SpecIcon({ id }: SpecIconProps) {
  const common = {
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.4,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
  };

  switch (id) {
    case "coverage":
      return (
        <svg viewBox="0 0 48 48" aria-hidden="true">
          <circle cx="24" cy="26" r="7" {...common} />
          <path d="M17 26h14M24 19v14" {...common} />
          <path d="M10 26a14 14 0 0 1 28 0" {...common} />
          <path d="M6 26a18 18 0 0 1 36 0" {...common} />
          <path d="M14 18l3 3M34 18l-3 3M14 34l3-3M34 34l-3-3" {...common} />
        </svg>
      );
    case "range":
      return (
        <svg viewBox="0 0 48 48" aria-hidden="true">
          <circle cx="24" cy="24" r="12" {...common} />
          <circle cx="24" cy="24" r="5" {...common} />
          <path d="M24 8v4M24 36v4M8 24h4M36 24h4" {...common} />
        </svg>
      );
    case "accuracy":
      return (
        <svg viewBox="0 0 48 48" aria-hidden="true">
          <path
            d="M14 14h5M14 14v5M34 14h-5M34 14v5M14 34h5M14 34v-5M34 34h-5M34 34v-5"
            {...common}
          />
          <circle cx="24" cy="24" r="3.5" {...common} />
        </svg>
      );
    case "altitude":
      return (
        <svg viewBox="0 0 48 48" aria-hidden="true">
          <path d="M16 30l8-5 8 5v8l-8 5-8-5z" {...common} />
          <path d="M16 30l8 5 8-5M24 25v10" {...common} />
          <path d="M36 14v20M33 17l3-3 3 3M33 31l3 3 3-3" {...common} />
        </svg>
      );
    case "targets":
      return (
        <svg viewBox="0 0 48 48" aria-hidden="true">
          <circle cx="22" cy="26" r="10" {...common} />
          <circle cx="22" cy="26" r="5" {...common} />
          <circle cx="22" cy="26" r="1.5" fill="currentColor" stroke="none" />
          <path d="M30 18l8-8M34 10h4v4" {...common} />
        </svg>
      );
    case "waterproof":
      return (
        <svg viewBox="0 0 48 48" aria-hidden="true">
          <path
            d="M24 14v4M16 20h16a2 2 0 0 1 0 4H16a2 2 0 0 1 0-4z"
            {...common}
          />
          <path d="M18 24c0 6 2.5 10 6 12 3.5-2 6-6 6-12" {...common} />
          <path
            d="M18 12c0-1.5 1-3 2.5-3S23 10.5 23 12M25 11c0-1.5 1-3 2.5-3S30 9.5 30 11"
            {...common}
          />
        </svg>
      );
    case "weather":
      return (
        <svg viewBox="0 0 48 48" aria-hidden="true">
          <circle cx="24" cy="24" r="10" {...common} />
          <path d="M24 18v6l4 2" {...common} />
          <path d="M34 18a14 14 0 1 1-4-8" {...common} />
          <path d="M34 10v8h-8" {...common} />
        </svg>
      );
    default:
      return (
        <svg viewBox="0 0 48 48" aria-hidden="true">
          <circle cx="24" cy="24" r="10" {...common} />
        </svg>
      );
  }
}

type DesignTargetsProps = {
  label: string;
  specs: readonly {
    id: string;
    label: string;
    value?: string;
  }[];
};

export function DesignTargets({ label, specs }: DesignTargetsProps) {
  const topCount = Math.floor(specs.length / 2) + 1;
  const rows = [specs.slice(0, topCount), specs.slice(topCount)].filter(
    (row) => row.length > 0,
  );

  return (
    <div className="node-specs-block">
      <p className="eyebrow">{label}</p>
      <div className="node-specs" aria-label="QVET platform design principles">
        {rows.map((row) => (
          <ul
            className="node-specs__row"
            key={row.map((spec) => spec.id).join("-")}
          >
            {row.map((spec) => (
              <li key={spec.id} className="node-specs__item">
                <div className="node-specs__icon">
                  <SpecIcon id={spec.id} />
                </div>
                <p className="node-specs__label">{spec.label}</p>
                {spec.value ? (
                  <p className="node-specs__value">{spec.value}</p>
                ) : null}
              </li>
            ))}
          </ul>
        ))}
      </div>
    </div>
  );
}
