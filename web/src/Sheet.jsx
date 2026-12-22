import { Fragment, useLayoutEffect, useRef, useState } from "react";
import { cut, stroke } from "./text.js";

const WIDE = "(min-width: 960px)";

// The message as it was sent, with pen marks on the words behind each reason.
export default function Sheet({ text, marks, active, onPick, children }) {
  const sheet = useRef(null);
  const [drawn, setDrawn] = useState({ strokes: [], notes: {}, height: 0 });

  useLayoutEffect(() => {
    const measure = () => {
      const root = sheet.current;
      if (!root) return;
      const origin = root.getBoundingClientRect();
      const strokes = [], tops = {};
      for (const mark of marks) {
        const lines = [];
        for (const el of root.querySelectorAll(`[data-marks~="${mark.number}"]`)) {
          for (const r of el.getClientRects()) {
            if (r.width < 1) continue;
            const line = lines.find((l) => Math.abs(l.top - r.top) < 6);
            if (line) { line.left = Math.min(line.left, r.left); line.right = Math.max(line.right, r.right); }
            else lines.push({ top: r.top, bottom: r.bottom, left: r.left, right: r.right });
          }
        }
        if (!lines.length) continue;
        const circle = lines.length === 1 && lines[0].right - lines[0].left < 260;
        lines.forEach((l, i) => strokes.push({
          number: mark.number, key: `${mark.number}-${i}`,
          d: stroke(circle ? "circle" : "line", { x: l.left - origin.left, y: l.top - origin.top + 3, width: l.right - l.left, height: l.bottom - l.top - 6 }, mark.number * 7 + i),
        }));
        tops[mark.number] = { y: lines[0].top - origin.top, right: lines[0].right - origin.left };
      }
      // Notes stand beside their words and move down when two would overlap.
      const notes = {};
      let free = 0;
      if (matchMedia(WIDE).matches) {
        for (const mark of [...marks].sort((a, b) => (tops[a.number]?.y ?? 0) - (tops[b.number]?.y ?? 0))) {
          const el = root.querySelector(`[data-note="${mark.number}"]`);
          if (!el) continue;
          notes[mark.number] = Math.max(free, (tops[mark.number]?.y ?? 0) - 6);
          free = notes[mark.number] + el.offsetHeight + 18;
        }
      }
      setDrawn({ strokes, notes, height: free });
    };
    measure();
    document.fonts?.ready.then(measure);
    const watcher = new ResizeObserver(measure);
    watcher.observe(sheet.current);
    return () => watcher.disconnect();
  }, [text, marks]);

  return (
    <div className={`sheet ${text.length < 240 ? "short" : ""}`} ref={sheet} style={{ "--notes": `${drawn.height}px` }}>
      <p className="message">
        {cut(text, marks).map((piece, i) => (
          <Fragment key={i}>
            {piece.marks.length
              ? <mark data-marks={piece.marks.join(" ")} className={piece.marks.includes(active) ? "on" : ""}
                  onClick={() => onPick(piece.marks[0])}>{piece.text}</mark>
              : piece.text}
            {piece.ends.map((n) => <sup key={n} aria-hidden="true">{n}</sup>)}
          </Fragment>
        ))}
      </p>
      <svg className="pen" aria-hidden="true">
        {drawn.strokes.map((s) => (
          <path key={s.key} d={s.d} pathLength="1" className={active && active !== s.number ? "faded" : ""}
            style={{ animationDelay: `${(s.number - 1) * 0.3 + 0.2}s` }} />
        ))}
      </svg>
      <ol className="notes" aria-label="Reasons">
        {marks.map((m) => (
          <li key={m.number} data-note={m.number} className={active === m.number ? "on" : ""}
            style={{ top: drawn.notes[m.number], animationDelay: `${(m.number - 1) * 0.3 + 0.35}s` }}>
            <button type="button" aria-pressed={active === m.number} onClick={() => onPick(m.number)}>
              <span className="number">{m.number}</span>
              <span><strong>{m.title}</strong><q>{m.quote.length > 60 ? m.quote.slice(0, 58) + "…" : m.quote}</q><span className="detail">{m.detail}</span></span>
            </button>
          </li>
        ))}
      </ol>
      {children}
    </div>
  );
}
