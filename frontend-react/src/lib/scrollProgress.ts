export function observeScrollProgress(
  section: HTMLElement,
  onProgress: (progress: number) => void,
): () => void {
  let scrollContainer = section.parentElement;
  while (scrollContainer && scrollContainer !== document.body) {
    const overflowY = window.getComputedStyle(scrollContainer).overflowY;
    if (overflowY === "auto" || overflowY === "scroll") break;
    scrollContainer = scrollContainer.parentElement;
  }
  const container = scrollContainer === document.body ? null : scrollContainer;
  const scrollTarget: HTMLElement | Window = container ?? window;
  let frame = 0;

  const update = () => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => {
      const sectionBounds = section.getBoundingClientRect();
      const containerTop = container?.getBoundingClientRect().top ?? 0;
      const viewportHeight = container?.clientHeight || window.innerHeight || 1;
      const progress = Math.max(
        0,
        Math.min(
          1,
          (containerTop + viewportHeight - sectionBounds.top)
            / (viewportHeight + sectionBounds.height),
        ),
      );
      onProgress(progress);
    });
  };

  scrollTarget.addEventListener("scroll", update, { passive: true });
  window.addEventListener("resize", update);
  update();

  return () => {
    cancelAnimationFrame(frame);
    scrollTarget.removeEventListener("scroll", update);
    window.removeEventListener("resize", update);
  };
}
