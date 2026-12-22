import { useMemo, useRef, useState } from "react";
import Sheet from "./Sheet.jsx";
import { dissect, toUnits } from "./text.js";

const EXAMPLES = [
  ["A bank threat", "Dear customer, your SBI YONO account will be blocked today. Please update your PAN details to continue: https://sbi-kyc-update.xyz/verify"],
  ["A power cut warning", "Dear consumer, your electricity power will be disconnected tonight at 9.30 pm because your previous month bill was not updated. Please immediately contact our officer 98765 43210."],
  ["हिंदी में", "प्रिय ग्राहक, आपका केवाईसी समाप्त हो गया है। आपका खाता आज ही बंद कर दिया जाएगा। कृपया ओटीपी बताएं।"],
  ["A real OTP", "482913 is your OTP for login to HDFC NetBanking. Do not share it with anyone. HDFC Bank will never call you for it."],
];

const Icon = ({ level }) => (
  <svg viewBox="0 0 48 48" className="icon" aria-hidden="true">
    {level === "scam" && <><path d="M15 3h18l12 12v18L33 45H15L3 33V15z" /><path className="cut" d="M16 16l16 16M32 16L16 32" /></>}
    {level === "careful" && <><path d="M24 4l22 39H2z" /><path className="cut" d="M24 18v12M24 36.2v.3" /></>}
    {level === "clear" && <><circle className="ring" cx="21" cy="21" r="15" /><path className="ring" d="M32 32l12 12" /></>}
  </svg>
);

async function ask(text, lookUp) {
  let response;
  try {
    response = await fetch("/api/check", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, look_up: lookUp }),
    });
  } catch {
    throw new Error("We couldn't reach the checker. Check your connection and try again.");
  }
  if (response.status === 429) throw new Error("That's a lot of checks. Wait a minute and try again.");
  if (response.status === 422) throw new Error("That's too long to check. Paste up to 5,000 characters.");
  if (!response.ok) throw new Error("The checker had a problem. Try again in a moment.");
  return response.json();
}

function LinkCard({ link, busy, lookedUp, onLookUp }) {
  const parts = dissect(link.url, link.owner_domain);
  const { trail, age } = link;
  return (
    <article className="link">
      <p className="address"><span>{parts.before}</span><b>{parts.owner}</b><span>{parts.after}</span></p>
      <p className="says">
        {link.official_brand
          ? <>This is an official website of <strong>{link.official_brand}</strong>.</>
          : <>Whoever registered <strong>{link.owner_domain || link.host}</strong> runs this website. They can write anything they like in the grey parts.</>}
      </p>
      {lookedUp ? (
        <dl>
          <div><dt>Registered</dt><dd>{age?.registered ? `${age.registered}, ${age.days.toLocaleString("en-IN")} days ago` : "Couldn't find out"}</dd></div>
          <div><dt>Leads to</dt><dd>{trail?.final ? (link.leads_to === link.owner_domain ? "The same website" : link.leads_to) : `Couldn't find out. ${trail?.detail ?? ""}`}</dd></div>
        </dl>
      ) : (
        <p className="lookup">
          <button type="button" className="quiet" disabled={busy} onClick={onLookUp}>{busy ? "Looking it up…" : "Look it up online"}</button>
          <small>Our server visits the link, not your phone.</small>
        </p>
      )}
    </article>
  );
}

function AlreadyActed() {
  return (
    <details className="acted">
      <summary>I already clicked, replied or paid</summary>
      <ol>
        <li><strong>If money left your account, call <a href="tel:1930">1930</a> now.</strong> It is India's cyber fraud helpline. The sooner you call, the better the chance of stopping the payment.</li>
        <li><strong>Call your bank</strong> on the number printed on your card. Ask them to block the card, UPI or net banking.</li>
        <li><strong>If you installed an app they sent</strong>, switch off mobile data and Wi-Fi, then remove it.</li>
        <li><strong>Change any password you typed</strong>, from another device if you can.</li>
        <li><strong>Report it</strong> at <a href="https://cybercrime.gov.in" target="_blank" rel="noreferrer">cybercrime.gov.in</a>. Keep the message as proof.</li>
      </ol>
    </details>
  );
}

export default function App() {
  const [text, setText] = useState("");
  const [result, setResult] = useState(null);
  const [active, setActive] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const verdict = useRef(null), box = useRef(null);

  // Numbered in reading order, so the eye can go down the message and the notes together.
  const marks = useMemo(() => (result?.reasons ?? []).map((r) => {
    const [start, end] = toUnits(result.text, [r.start, r.end]);
    return { ...r, start, end };
  }).sort((a, b) => a.start - b.start || a.end - b.end).map((m, i) => ({ ...m, number: i + 1 })), [result]);

  async function run(value, lookUp = false) {
    if (!value.trim()) { setError("Paste a message or a link first."); box.current?.focus(); return; }
    setBusy(true); setError("");
    try {
      const answer = await ask(value, lookUp);
      setResult({ ...answer, text: value }); setActive(0);
      if (!lookUp) requestAnimationFrame(() => { verdict.current?.focus({ preventScroll: true }); scrollTo({ top: 0 }); });
    } catch (problem) { setError(problem.message); }
    setBusy(false);
  }
  const again = () => { setResult(null); setText(""); setError(""); requestAnimationFrame(() => box.current?.focus()); };

  return (
    <div className={`desk ${result ? result.level : "blank"}`}>
      <header>
        <a className="name" href="/" onClick={(e) => { e.preventDefault(); again(); }}>
          <svg viewBox="0 0 90 34" aria-hidden="true"><path d="M8 20C4 6 40 1 66 5s22 22-10 25S4 28 9 14" /></svg>Red Pen
        </a>
        {result && <button type="button" className="quiet" onClick={again}>Check another</button>}
      </header>

      <main>
        {!result ? (
          <form onSubmit={(e) => { e.preventDefault(); run(text); }}>
            <h1>Got a message that feels wrong?</h1>
            <p className="lead">Paste it here. We'll mark the parts that give a scam away.</p>
            <div className="sheet writing">
              <label htmlFor="message">Message or link</label>
              <textarea id="message" ref={box} value={text} maxLength={5000} rows={6} aria-describedby="promise problem"
                placeholder="Copy the SMS, WhatsApp message or email and paste it here. Don't open its links."
                onChange={(e) => { setText(e.target.value); setError(""); }}
                onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) run(text); }} />
              <div className="actions">
                <button type="submit" className="go" disabled={busy}>{busy ? "Reading it…" : "Check it"}</button>
                <p id="promise">We don't save what you paste.</p>
              </div>
            </div>
            <p id="problem" className="error" role="alert">{error}</p>
            <div className="examples">
              <h2>Or see how it works on</h2>
              {EXAMPLES.map(([label, value]) => (
                <button type="button" key={label} disabled={busy} onClick={() => { setText(value); run(value); }}>{label}</button>
              ))}
            </div>
          </form>
        ) : (
          <>
            <section className="verdict" aria-live="polite">
              <Icon level={result.level} />
              <div>
                <h1 ref={verdict} tabIndex={-1}>{result.headline}</h1>
                <p>{result.action}</p>
                {result.advertising && <p className="aside">It reads like advertising.</p>}
              </div>
            </section>
            <Sheet text={result.text} marks={marks} active={active} onPick={(n) => setActive(n === active ? 0 : n)}>
              {result.links.length > 0 && (
                <section className="links">
                  <h2>{result.links.length > 1 ? "Who really runs these links" : "Who really runs this link"}</h2>
                  {result.links.map((link, i) => (
                    <LinkCard key={i} link={link} busy={busy} lookedUp={result.checks.looked_up} onLookUp={() => run(result.text, true)} />
                  ))}
                </section>
              )}
            </Sheet>
            <p className="error" role="alert">{error}</p>
            <AlreadyActed />
            <p className="limits">
              This check can be wrong in both directions.
              {!result.checks.looked_up && result.links.length > 0 && " It hasn't opened the link or checked how old the website is."}
              {" "}If you're unsure, call the company on a number you find yourself.
            </p>
          </>
        )}
      </main>
    </div>
  );
}
