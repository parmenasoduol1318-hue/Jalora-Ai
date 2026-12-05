import { useEffect, useRef, useState } from "react";
import { observeScrollProgress } from "../lib/scrollProgress";

interface ScrollytellingSectionProps {
  eyebrow: string;
  title: string;
  description: string;
  accentLabel?: string;
  frameUrls?: string[];
  reducedMotion?: boolean;
}

export function ScrollytellingSection({
  eyebrow,
  title,
  description,
  accentLabel,
  frameUrls,
  reducedMotion,
}: ScrollytellingSectionProps) {
  const sectionRef = useRef<HTMLElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [progress, setProgress] = useState(0);
  const [frameStatus, setFrameStatus] = useState<"idle" | "loading" | "loaded" | "error">("idle");
  const framesRef = useRef<HTMLImageElement[]>([]);

  useEffect(() => {
    const section = sectionRef.current;
    if (!section) return;
    const mediaReduced = reducedMotion
      ?? window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (mediaReduced) {
      setProgress(1);
      section.style.setProperty("--scrolly-progress", "1");
      return;
    }
    return observeScrollProgress(section, (next) => {
      setProgress(next);
      section.style.setProperty("--scrolly-progress", next.toFixed(4));
    });
  }, [reducedMotion]);

  useEffect(() => {
    if (!frameUrls?.length) {
      setFrameStatus("idle");
      framesRef.current = [];
      return;
    }
    let cancelled = false;
    setFrameStatus("loading");
    Promise.all(frameUrls.map((src) => new Promise<HTMLImageElement>((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = () => reject(new Error(`Could not preload ${src}`));
      image.src = src;
    }))).then((frames) => {
      if (!cancelled) {
        framesRef.current = frames;
        setFrameStatus("loaded");
      }
    }).catch(() => {
      if (!cancelled) {
        framesRef.current = [];
        setFrameStatus("error");
      }
    });
    return () => { cancelled = true; };
  }, [frameUrls]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const frames = framesRef.current;
    if (!frames.length) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const frameIndex = Math.min(
      frames.length - 1,
      Math.floor(progress * frames.length),
    );
    const image = frames[frameIndex];
    const rect = canvas.getBoundingClientRect();
    const pixelRatio = Math.min(window.devicePixelRatio || 1, 2);
    const width = Math.max(1, Math.floor(rect.width * pixelRatio));
    const height = Math.max(1, Math.floor(rect.height * pixelRatio));
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    ctx.clearRect(0, 0, width, height);
    const scale = Math.max(width / image.naturalWidth, height / image.naturalHeight);
    const drawWidth = image.naturalWidth * scale;
    const drawHeight = image.naturalHeight * scale;
    ctx.drawImage(
      image,
      (width - drawWidth) / 2,
      (height - drawHeight) / 2,
      drawWidth,
      drawHeight,
    );
  }, [frameStatus, progress, frameUrls]);

  return (
    <section ref={sectionRef} className="scrolly-section" aria-label={title}>
      <div className="scrolly-canvas-wrap" aria-hidden={frameUrls?.length ? undefined : true}>
        {frameUrls?.length ? (
          <>
            <canvas ref={canvasRef} className="scrolly-canvas" />
            <span
              role="status"
              aria-live="polite"
              style={{ position: "absolute", left: 10, bottom: 10, zIndex: 2 }}
            >
              {frameStatus === "loading" ? "Loading scroll frames..." : frameStatus === "error" ? "Scroll frames could not be loaded." : ""}
            </span>
          </>
        ) : (
          <div className="scrolly-visual">
            <div className="scrolly-orbit scrolly-orbit-one" />
            <div className="scrolly-orbit scrolly-orbit-two" />
            {accentLabel && <span className="scrolly-accent">{accentLabel}</span>}
          </div>
        )}
      </div>
      <div className="scrolly-copy">
        <span className="scrolly-eyebrow">{eyebrow}</span>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
    </section>
  );
}
