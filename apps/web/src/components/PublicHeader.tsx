"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { BrandIdentity } from "./ui/BrandIdentity";
import { CloseIcon, MenuIcon } from "./ui/Icons";
import { ThemeToggle } from "./ui/ThemeToggle";

export function PublicHeader({ children }: { children?: ReactNode }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const menuLinks = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (menuOpen) menuLinks.current?.querySelector("a")?.focus();
  }, [menuOpen]);

  return (
    <header className="home-header">
      <div className="home-container">
        <Link href="/" className="home-brand" aria-label="ChurnBrief home">
          <BrandIdentity />
        </Link>
        <nav
          aria-label="Main navigation"
          className="home-nav"
          onBlur={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget)) setMenuOpen(false);
          }}
          onKeyDown={(event) => {
            if (event.key === "Escape" && menuOpen) {
              setMenuOpen(false);
              menuButton.current?.focus();
            }
          }}
        >
          <div
            ref={menuLinks}
            id="public-navigation-links"
            className="home-nav-links"
            data-expanded={menuOpen}
            onClick={(event) => {
              if (event.target instanceof Element && event.target.closest("a")) setMenuOpen(false);
            }}
          >
            {children}
            <Link href="/login" className="workspace-button home-mobile-signin">Sign in</Link>
          </div>
          <ThemeToggle />
          <Link href="/login" className="workspace-button home-desktop-signin">Sign in</Link>
          <button
            type="button"
            ref={menuButton}
            className="workspace-button home-menu-toggle"
            aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={menuOpen}
            aria-controls="public-navigation-links"
            onClick={() => setMenuOpen(!menuOpen)}
          >
            {menuOpen ? <CloseIcon className="size-5" /> : <MenuIcon className="size-5" />}
          </button>
        </nav>
      </div>
    </header>
  );
}
