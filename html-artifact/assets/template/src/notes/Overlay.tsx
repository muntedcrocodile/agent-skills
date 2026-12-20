import { useLayoutEffect, useState } from "react";
import { labelFor, type Destination } from "./anchors";

// Track scrolling containers, SVG transforms and report reflows without touching the report.
export function Overlay({ destination, picking }: { destination: Destination; picking: boolean }) {
  const [rect, setRect] = useState<DOMRect>();
  useLayoutEffect(() => {
    const source = destination.range ?? destination.element;
    function measure() {
      setRect(source.getBoundingClientRect());
    }
    measure();
    const resize = new ResizeObserver(measure);
    resize.observe(destination.element);
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    return () => {
      resize.disconnect();
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", measure, true);
    };
  }, [destination]);

  if (!rect || !rect.width || !rect.height) return null;
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-[60] overflow-hidden print:hidden">
      <div className="absolute rounded-sm bg-sky-400/15 outline-2 outline-offset-2 outline-sky-500"
        style={{ top: rect.top, left: rect.left, width: rect.width, height: rect.height }} />
      {picking && (
        <span className="absolute max-w-[min(18rem,90vw)] truncate rounded bg-accent px-2 py-1 text-xs font-medium text-white"
          style={{ top: Math.max(4, rect.top - 32), left: Math.max(4, Math.min(rect.left, innerWidth - 300)) }}>
          {labelFor(destination.element)}
        </span>
      )}
    </div>
  );
}
