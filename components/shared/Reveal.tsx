import { type CSSProperties, type ReactNode } from "react";

type RevealProps = {
  as?: "div" | "li";
  children: ReactNode;
  className?: string;
  delay?: number;
  variant?: "default" | "heading" | "media";
};

type RevealStyle = CSSProperties & {
  "--reveal-delay"?: string;
};

export function Reveal({
  as: Component = "div",
  children,
  className,
  delay = 0,
  variant = "default",
}: RevealProps) {
  const style: RevealStyle = {
    "--reveal-delay": `${Math.max(0, delay) * 1000}ms`,
  };

  return (
    <Component
      className={["reveal", className].filter(Boolean).join(" ")}
      data-reveal-kind={variant}
      style={style}
    >
      {children}
    </Component>
  );
}
