import { useLayoutEffect, useRef, useState } from "react";
import { cut, stroke } from "./text.js";

// The message fills the screen. The clue being read is sharp, the rest of the text steps back.
export default function Message({ text, clues, active, all, onPick }) {
  const root = useRef(null);
  const [strokes, setStrokes] = useState([]);

  useLayoutEffect(() => {
    const measure = () => {
      if (!root.current) return;
      const origin = root.current.getBoundingClientRect();
      setStrokes(clues.flatMap(({ number }) => {
        const lines = [];
        for (const el of root.current.querySelectorAll(`[data-clues~="${number}"]`)) {
          for (const r of el.getClientRects()) {
            if (r.width < 1) continue;
            const line = lines.find((l) => Math.abs(l.top - r.top) < 6);
            if (line) { line.left = Math.min(line.left, r.left); line.right = Math.max(line.right, r.right); }
            else lines.push({ top: r.top, bottom: r.bottom, left: r.left, right: r.right });
          }
        }
        const circle = lines.length === 1 && lines[0].right - lines[0].left < 6 * (lines[0].bottom - lines[0].top);
        return lines.map((l, i) => ({
          number, key: `${number}-${i}`, delay: i * 0.18,
          d: stroke(circle ? "circle" : "line", { x: l.left - origin.left, y: l.top - origin.top + 1, width: l.right - l.left, height: l.bottom - l.top - 2 }, number * 7 + i),
        }));
      }));
    };
    measure();
    document.fonts?.ready.then(measure);
    const watcher = new ResizeObserver(measure);
    watcher.observe(root.current);
    return () => watcher.disconnect();
  }, [text, clues]);

  // In a long message the next clue can be off screen.
  useLayoutEffect(() => {
    if (all || active < 2) return;
    root.current.querySelector(`[data-clues~="${active}"]`)?.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }, [active, all]);

  const stepping = clues.length > 0 && !all;
  return (
    <div className={`message ${stepping ? "stepping" : ""}`} ref={root}>
      <p>
        {cut(text, clues).map((piece, i) =>
          piece.marks.length
            ? <mark key={i} data-clues={piece.marks.join(" ")} className={all || piece.marks.includes(active) ? "on" : ""}
                onClick={() => onPick(piece.marks.includes(active) ? active : piece.marks[0])}>{piece.text}</mark>
            : <span key={i}>{piece.text}</span>)}
      </p>
      <svg aria-hidden="true">
        {strokes.map((s) => (
          <path key={s.key} d={s.d} pathLength="1" className={all || s.number === active ? "on" : ""} style={{ animationDelay: `${s.delay}s` }} />
        ))}
      </svg>
    </div>
  );
}
