import { useLayoutEffect, useState } from "react";

export function QuoteButton({ range, onQuote }: { range: Range; onQuote: () => void }) {
  const [rect, setRect] = useState<DOMRect>();
  useLayoutEffect(() => {
    const measure = () => setRect(range.getBoundingClientRect());
    measure();
    window.addEventListener("scroll", measure, true);
    window.addEventListener("resize", measure);
    return () => {
      window.removeEventListener("scroll", measure, true);
      window.removeEventListener("resize", measure);
    };
  }, [range]);
  if (!rect || rect.bottom < 0 || rect.top > innerHeight) return null;
  return (
    <button type="button" className="fixed z-40 rounded-lg bg-accent px-3 py-2 text-sm font-medium text-white shadow-lg print:hidden"
      style={{
        top: rect.bottom + 48 <= innerHeight ? rect.bottom + 6 : Math.max(4, rect.top - 46),
        left: Math.max(4, Math.min(rect.left, innerWidth - 160)),
      }}
      onMouseDown={event => event.preventDefault()} onClick={onQuote}>
      Quote selection
    </button>
  );
}
