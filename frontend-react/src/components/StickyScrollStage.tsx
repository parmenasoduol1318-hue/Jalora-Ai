import { useEffect, useRef, type ReactNode } from "react";
import { observeScrollProgress } from "../lib/scrollProgress";

interface StickyScrollStageProps {
  children: ReactNode;
  eyebrow?: string;
  title: string;
  className?: string;
}

export function StickyScrollStage({
  children,
  eyebrow,
  title,
  className = "",
}: StickyScrollStageProps) {
  const sectionRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const section = sectionRef.current;
    if (!section) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      section.style.setProperty("--sticky-scroll-progress", "1");
      return;
    }
    return observeScrollProgress(section, (progress) => {
      section.style.setProperty("--sticky-scroll-progress", progress.toFixed(4));
    });
  }, []);

  return (
    <section ref={sectionRef} className={`sticky-scroll-stage ${className}`} aria-label={title}>
      <div className="sticky-scroll-copy">
        {eyebrow && <span className="sticky-scroll-eyebrow">{eyebrow}</span>}
        <h2>{title}</h2>
      </div>
      <div className="sticky-scroll-content">{children}</div>
    </section>
  );
}
