"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

const NAV_LINKS = [
  { label: "Sensor Replay", href: "#visualizer" },
  { label: "WorldTile", href: "#world-tile" },
  { label: "Behavior Events", href: "#behavior" },
  { label: "Freshness Grid", href: "#freshness" },
  { label: "Missions & Rewards", href: "#missions" },
  { label: "Solana Escrow", href: "#settlement" },
] as const;

export function AutonomyNavigation() {
  const [activeHash, setActiveHash] = useState<string>("#visualizer");
  const [isScrolled, setIsScrolled] = useState(false);

  useEffect(() => {
    const handleScroll = () => {
      setIsScrolled(window.scrollY > 20);
    };
    handleScroll();
    window.addEventListener("scroll", handleScroll, { passive: true });
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  useEffect(() => {
    const sections = NAV_LINKS.map((link) =>
      document.querySelector<HTMLElement>(link.href),
    ).filter((section): section is HTMLElement => section !== null);
    const observer = new IntersectionObserver(
      (entries) => {
        const visibleEntry = entries.find((entry) => entry.isIntersecting);
        if (visibleEntry) {
          setActiveHash(`#${visibleEntry.target.id}`);
        }
      },
      { rootMargin: "-18% 0px -72%", threshold: 0 },
    );
    sections.forEach((section) => observer.observe(section));
    return () => observer.disconnect();
  }, []);

  return (
    <header
      className={`autonomy-nav ${isScrolled ? "autonomy-nav--scrolled" : ""}`}
    >
      <div className="autonomy-nav__inner">
        <div className="autonomy-nav__brand">
          <Link
            href="/autonomy#top"
            className="autonomy-nav__logo"
            aria-label="QVET Autonomy home"
          >
            <span className="autonomy-nav__logo-text">QVET</span>
            <span className="autonomy-nav__sub">AUTONOMY</span>
          </Link>
          <span className="autonomy-nav__badge">76-81 GHz FMCW NETWORK</span>
        </div>

        <nav
          className="autonomy-nav__links"
          aria-label="Autonomy Console Navigation"
        >
          {NAV_LINKS.map((link) => (
            <a
              key={link.href}
              href={link.href}
              className={`autonomy-nav__link ${activeHash === link.href ? "autonomy-nav__link--active" : ""}`}
              onClick={() => setActiveHash(link.href)}
              aria-current={activeHash === link.href ? "location" : undefined}
            >
              {link.label}
            </a>
          ))}
        </nav>

        <div className="autonomy-nav__actions">
          <Link href="/autonomy/demo" className="autonomy-nav__switch-btn">
            Open Live Demo
          </Link>
          <Link href="/" className="autonomy-nav__switch-btn">
            Switch to Traffic Console
          </Link>
        </div>
      </div>
    </header>
  );
}
