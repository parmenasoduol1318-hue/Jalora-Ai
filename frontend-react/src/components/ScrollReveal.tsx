import { useEffect, useRef, type ReactNode } from "react";

interface ScrollRevealProps {
  children: ReactNode;
  className?: string;
  delayMs?: number;
  threshold?: number;
}

export function ScrollReveal({
  children,
  className = "",
  delayMs = 0,
  threshold = 0.12,
}: ScrollRevealProps) {
  const ref = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      element.classList.add("scroll-reveal-visible");
      return;
    }
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          window.setTimeout(() => element.classList.add("scroll-reveal-visible"), delayMs);
          observer.unobserve(element);
        }
      });
    }, { threshold });
    observer.observe(element);
    return () => observer.disconnect();
  }, [delayMs, threshold]);

  return (
    <div ref={ref} className={`scroll-reveal ${className}`} style={{ "--scroll-reveal-delay": `${delayMs}ms` } as React.CSSProperties}>
      {children}
    </div>
  );
}
