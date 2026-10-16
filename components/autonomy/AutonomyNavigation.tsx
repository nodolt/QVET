"use client";

import Link from "next/link";
import Image from "next/image";
import { useEffect, useState } from "react";

const links = [
  { label: "Outputs", href: "#outputs" },
  { label: "Workflow", href: "#workflow" },
  { label: "Customers", href: "#customers" },
  { label: "Solana", href: "#marketplace" },
] as const;

export function AutonomyNavigation() {
  const [isOpen, setIsOpen] = useState(false);

  useEffect(() => {
    if (!isOpen) return;

    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setIsOpen(false);
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [isOpen]);

  return (
    <header className="autonomy-marketing-nav" data-open={isOpen || undefined}>
      <div className="autonomy-marketing-nav__inner">
        <Link
          href="/"
          className="autonomy-marketing-nav__brand"
          aria-label="QVET home"
        >
          <Image
            className="autonomy-marketing-nav__logo"
            src="/logo-button.svg"
            alt=""
            width={233}
            height={78}
            priority
          />
          <span className="mono-label">Autonomy application</span>
        </Link>

        <button
          className="autonomy-marketing-nav__toggle"
          type="button"
          aria-expanded={isOpen}
          aria-controls="autonomy-marketing-navigation"
          onClick={() => setIsOpen((current) => !current)}
        >
          {isOpen ? "Close" : "Menu"}
        </button>

        <nav
          className="autonomy-marketing-nav__links"
          id="autonomy-marketing-navigation"
          aria-label="QVET Autonomy application"
        >
          {links.map((link) => (
            <a
              key={link.href}
              href={link.href}
              onClick={() => setIsOpen(false)}
            >
              {link.label}
            </a>
          ))}
          <Link href="/autonomy/demo" onClick={() => setIsOpen(false)}>
            Technical demo
          </Link>
        </nav>
      </div>
    </header>
  );
}
