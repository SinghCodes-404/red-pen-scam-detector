const short = (quote) => (quote.length > 70 ? quote.slice(0, 68) + "…" : quote);

export default function Clues({ clues, active, all, quoted, onPick, onAll }) {
  if (!clues.length) return null;
  if (all) {
    return (
      <div className="dock every">
        <ol>
          {clues.map((c) => <li key={c.number}><h2>{c.title}</h2><q>{short(c.quote)}</q><p>{c.detail}</p></li>)}
        </ol>
        {clues.length > 1 && <button type="button" className="plain" onClick={() => onAll(false)}>One at a time</button>}
      </div>
    );
  }
  const clue = clues[active - 1], last = active === clues.length;
  return (
    <div className="dock">
      <div className="clue" aria-live="polite" key={clue.number}>
        <h2>{clue.title}</h2>
        {quoted && <q>{short(clue.quote)}</q>}
        <p>{clue.detail}</p>
      </div>
      {clues.length > 1 && (
        <div className="steps">
          <span className="dots" role="img" aria-label={`Clue ${active} of ${clues.length}`}>
            {clues.map((c) => <i key={c.number} className={c.number === active ? "on" : ""} />)}
          </span>
          <button type="button" className="plain" onClick={() => onAll(true)}>Show all</button>
          <button type="button" className="solid" onClick={() => onPick(last ? 1 : active + 1)}>{last ? "First clue" : "Next clue"}</button>
        </div>
      )}
    </div>
  );
}
