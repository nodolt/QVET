"use client";

import { type ReactNode, useEffect, useRef, useState } from "react";

import { siteContent } from "@/content/site-content";

const observedSections = [
  { id: "system-overview", navHref: "#system-overview" },
  { id: "product-status", navHref: "#product-status" },
  { id: "quantum-verse", navHref: "#quantum-verse" },
  { id: "benchmark", navHref: "#benchmark" },
  { id: "difference", navHref: "#difference" },
  { id: "contact", navHref: "#contact" },
] as const;

export function Navigation({ brandLogo }: { brandLogo: ReactNode }) {
  const toggleRef = useRef<HTMLButtonElement>(null);
  const navRef = useRef<HTMLElement>(null);
  const lockedScrollYRef = useRef(0);
  const restoreFocusRef = useRef(false);
  const [isPastHero, setIsPastHero] = useState(false);
  const [isOpen, setIsOpen] = useState(false);
  const [activeHref, setActiveHref] = useState<string>();

  useEffect(() => {
    const hero = document.querySelector<HTMLElement>("#top");
    if (!hero) return;

    const heroObserver = new IntersectionObserver(
      ([entry]) => setIsPastHero(!entry?.isIntersecting),
      { rootMargin: "-80px 0px 0px 0px", threshold: 0 },
    );
    heroObserver.observe(hero);

    return () => heroObserver.disconnect();
  }, []);

  useEffect(() => {
    const sections = observedSections
      .map((item) => ({
        ...item,
        element: document.getElementById(item.id),
      }))
      .filter(
        (
          item,
        ): item is (typeof observedSections)[number] & {
          element: HTMLElement;
        } => Boolean(item.element),
      );

    const sectionObserver = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort(
            (a, b) =>
              Math.abs(a.boundingClientRect.top) -
              Math.abs(b.boundingClientRect.top),
          )[0];

        const match = sections.find((item) => item.element === visible?.target);
        if (match) setActiveHref(match.navHref);
      },
      { rootMargin: "-24% 0px -66% 0px", threshold: 0 },
    );

    sections.forEach(({ element }) => sectionObserver.observe(element));
    return () => sectionObserver.disconnect();
  }, []);

  useEffect(() => {
    const desktopQuery = window.matchMedia("(min-width: 901px)");
    const closeOnDesktop = (event: MediaQueryListEvent) => {
      if (event.matches) setIsOpen(false);
    };
    desktopQuery.addEventListener("change", closeOnDesktop);
    return () => desktopQuery.removeEventListener("change", closeOnDesktop);
  }, []);

  useEffect(() => {
    if (!isOpen) return;

    const body = document.body;
    const main = document.querySelector<HTMLElement>("main");
    const footer = document.querySelector<HTMLElement>("footer");
    const toggle = toggleRef.current;
    const previousStyles = {
      position: body.style.position,
      top: body.style.top,
      width: body.style.width,
      overflow: body.style.overflow,
    };

    lockedScrollYRef.current = window.scrollY;
    body.dataset.navOpen = "true";
    body.style.position = "fixed";
    body.style.top = `-${lockedScrollYRef.current}px`;
    body.style.width = "100%";
    body.style.overflow = "hidden";
    main?.setAttribute("inert", "");
    footer?.setAttribute("inert", "");

    const focusFrame = window.requestAnimationFrame(() => {
      navRef.current?.querySelector<HTMLAnchorElement>("a")?.focus();
    });

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        restoreFocusRef.current = true;
        setIsOpen(false);
        return;
      }

      if (event.key !== "Tab") return;

      const focusable = [
        toggle,
        ...Array.from(
          navRef.current?.querySelectorAll<HTMLAnchorElement>("a") ?? [],
        ),
      ].filter(
        (element): element is HTMLButtonElement | HTMLAnchorElement =>
          element !== null,
      );

      const first = focusable[0];
      const last = focusable.at(-1);
      if (!first || !last) return;

      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    window.addEventListener("keydown", handleKeyDown);

    return () => {
      window.cancelAnimationFrame(focusFrame);
      window.removeEventListener("keydown", handleKeyDown);
      delete body.dataset.navOpen;
      body.style.position = previousStyles.position;
      body.style.top = previousStyles.top;
      body.style.width = previousStyles.width;
      body.style.overflow = previousStyles.overflow;
      main?.removeAttribute("inert");
      footer?.removeAttribute("inert");
      window.scrollTo(0, lockedScrollYRef.current);

      if (restoreFocusRef.current) {
        restoreFocusRef.current = false;
        toggle?.focus();
      }
    };
  }, [isOpen]);

  const toggleMenu = () => {
    if (isOpen) restoreFocusRef.current = true;
    setIsOpen((current) => !current);
  };

  const closeFromLink = () => {
    restoreFocusRef.current = false;
    setIsOpen(false);
  };

  const goToHero = (event: React.MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault();
    restoreFocusRef.current = false;

    if (isOpen) {
      lockedScrollYRef.current = 0;
      setIsOpen(false);
    }

    window.scrollTo({ top: 0, behavior: "smooth" });
    window.history.replaceState(null, "", "#top");
  };

  return (
    <header
      className="site-nav"
      data-past-hero={isPastHero || undefined}
      data-open={isOpen || undefined}
    >
      <div className="site-nav__inner">
        <a
          className="nav-brand"
          href="#top"
          aria-label="QVET, back to top"
          onClick={goToHero}
        >
          {brandLogo}
        </a>

        <button
          ref={toggleRef}
          className="nav-toggle"
          type="button"
          aria-expanded={isOpen}
          aria-controls="primary-navigation"
          onClick={toggleMenu}
        >
          <span>{isOpen ? "Close" : "Menu"}</span>
          <span className="nav-toggle__mark" aria-hidden="true" />
        </button>

        <nav
          ref={navRef}
          className="primary-nav"
          id="primary-navigation"
          aria-label="Primary navigation"
        >
          {siteContent.navigation.map((item) => (
            <a
              key={item.href}
              href={item.href}
              aria-current={activeHref === item.href ? "page" : undefined}
              onClick={closeFromLink}
            >
              {item.label}
            </a>
          ))}
        </nav>
      </div>
    </header>
  );
}
