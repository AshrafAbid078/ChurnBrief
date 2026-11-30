"use client";

import { useRef, useState } from "react";

const topics = [
  { id: "start-here", label: "Start here" },
  { id: "batches", label: "Batches" },
  { id: "dashboard", label: "Dashboard" },
  { id: "customers", label: "Customers" },
  { id: "segments", label: "Segments" },
  { id: "campaigns", label: "Campaigns" },
  { id: "pilot-outcomes", label: "Pilot outcomes" },
  { id: "model-info", label: "Model Info" },
  { id: "feedback", label: "Feedback" },
];

export function DocumentationContents() {
  const [open, setOpen] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);

  return (
    <nav
      className="docs-contents"
      aria-label="On this page"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape" && open) {
          setOpen(false);
          toggle.current?.focus();
        }
      }}
    >
      <h2>On this page</h2>
      <button
        ref={toggle}
        type="button"
        className="docs-contents-toggle"
        aria-expanded={open}
        aria-controls="documentation-topics"
        onClick={() => setOpen(!open)}
      >
        On this page
        <span className="docs-contents-chevron" aria-hidden="true" />
      </button>
      <ul id="documentation-topics" data-expanded={open}>
        {topics.map(({ id, label }) => (
          <li key={id}><a href={`#${id}`} onClick={() => setOpen(false)}>{label}</a></li>
        ))}
      </ul>
    </nav>
  );
}
