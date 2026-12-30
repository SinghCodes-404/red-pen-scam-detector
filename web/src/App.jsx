import { useEffect, useMemo, useRef, useState } from "react";
import Clues from "./Clues.jsx";
import Message from "./Message.jsx";
import { dissect, toUnits } from "./text.js";

const EXAMPLES = [
  ["A bank threat", "Dear customer, your SBI YONO account will be blocked today. Please update your PAN details to continue: https://sbi-kyc-update.xyz/verify"],
  ["A power cut warning", "Dear consumer, your electricity power will be disconnected tonight at 9.30 pm because your previous month bill was not updated. Please immediately contact our officer 98765 43210."],
  ["हिंदी में", "प्रिय ग्राहक, आपका केवाईसी समाप्त हो गया है। आपका खाता आज ही बंद कर दिया जाएगा। कृपया ओटीपी बताएं।"],
  ["A real OTP", "482913 is your OTP for login to HDFC NetBanking. Do not share it with anyone. HDFC Bank will never call you for it."],
];

// Short messages are set large. Long ones shrink so that they still fit a screen.
const size = (text) => (text.length <= 180 ? "large" : text.length <= 450 ? "medium" : "small");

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
          <button type="button" className="solid" disabled={busy} onClick={onLookUp}>{busy ? "Looking it up…" : "Look it up online"}</button>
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
  const [active, setActive] = useState(1);
  const [all, setAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const verdict = useRef(null), box = useRef(null);

  // Numbered in reading order, so stepping through them walks down the message.
  const clues = useMemo(() => (result?.reasons ?? []).map((r) => {
    const [start, end] = toUnits(result.text, [r.start, r.end]);
    return { ...r, start, end };
  }).sort((a, b) => a.start - b.start || a.end - b.end).map((m, i) => ({ ...m, number: i + 1 })), [result]);

  async function run(value, lookUp = false) {
    if (!value.trim()) { setError("Paste a message or a link first."); box.current?.focus(); return; }
    setBusy(true); setError("");
    try {
      const answer = await ask(value, lookUp);
      setResult({ ...answer, text: value });
      if (!lookUp) { setActive(1); setAll(false); }
    } catch (problem) { setError(problem.message); }
    setBusy(false);
  }
  const again = () => { setResult(null); setText(""); setError(""); };

  // The online checker sleeps when nobody is using it and takes seconds to wake.
  // Wake it as the page opens, so it is ready by the time a message is pasted.
  useEffect(() => { fetch("/api/health").catch(() => {}); }, []);

  // Move keyboard and screen reader users to the new screen. A look-up keeps them where they are.
  const opened = useRef(false);
  useEffect(() => {
    if (result) { opened.current = true; scrollTo({ top: 0 }); verdict.current.focus({ preventScroll: true }); }
    else if (opened.current) box.current.focus();
  }, [result?.text]);

  // The left and right arrow keys step through the clues.
  useEffect(() => {
    if (all || clues.length < 2) return;
    const step = (e) => {
      if (e.target.closest?.("input, textarea") || e.altKey || e.metaKey || e.ctrlKey) return;
      if (e.key === "ArrowRight") setActive((n) => Math.min(n + 1, clues.length));
      if (e.key === "ArrowLeft") setActive((n) => Math.max(n - 1, 1));
    };
    addEventListener("keydown", step);
    return () => removeEventListener("keydown", step);
  }, [all, clues]);

  return (
    <div className={`page ${result ? result.level : "blank"}`}>
      <div className="screen">
        <header>
          <a className="name" href="/" onClick={(e) => { e.preventDefault(); again(); }}>Red Pen
            <svg viewBox="0 0 40 6" aria-hidden="true"><path d="M1 3.5Q16 5.5 39 2" /></svg>
          </a>
          {result && <button type="button" className="solid" onClick={again}>Check another</button>}
        </header>

        {!result ? (
          <form onSubmit={(e) => { e.preventDefault(); run(text); }}>
            <div className="verdict">
              <h1>Got a message that feels wrong?</h1>
              <p>Paste it here. We'll show you the clues, one by one.</p>
            </div>
            <label className="hidden" htmlFor="message">Message or link</label>
            <textarea id="message" ref={box} className={size(text)} value={text} maxLength={5000} aria-describedby="promise problem"
              placeholder="Paste an SMS, a WhatsApp message, an email or a link"
              onChange={(e) => { setText(e.target.value); setError(""); }}
              onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) run(text); }} />
            <p id="problem" className="error" role="alert">{error}</p>
            <div className="dock">
              <div className="examples">
                <h2>Nothing to paste? Try one of these</h2>
                {EXAMPLES.map(([label, value]) => (
                  <button type="button" key={label} disabled={busy} onClick={() => { setText(value); run(value); }}>{label}</button>
                ))}
              </div>
              <div className="steps">
                <span id="promise">We don't save it</span>
                <button type="submit" className="solid go" disabled={busy}>{busy ? "Reading it…" : "Check it"}</button>
              </div>
            </div>
          </form>
        ) : (
          <main>
            <div className="verdict">
              <h1 ref={verdict} tabIndex={-1}>{result.headline}</h1>
              <p>{result.action}{result.advertising && " It reads like advertising."}</p>
            </div>
            <div className={`stage ${size(result.text)}`}>
              <Message text={result.text} clues={clues} active={active} all={all} onPick={(n) => { setActive(n); setAll(false); }} />
            </div>
            {/* In a long message the first clue may be off screen, so the card repeats its words. */}
            <Clues clues={clues} active={active} all={all} quoted={size(result.text) === "small"} onPick={setActive} onAll={(on) => { setAll(on); setActive(1); }} />
          </main>
        )}
      </div>

      {result && (
        <section className="more">
          <p className="error" role="alert">{error}</p>
          {result.links.length > 0 && (
            <>
              <h2>{result.links.length > 1 ? "Who really runs these links" : "Who really runs this link"}</h2>
              {result.links.map((link, i) => (
                <LinkCard key={i} link={link} busy={busy} lookedUp={result.checks.looked_up} onLookUp={() => run(result.text, true)} />
              ))}
            </>
          )}
          <AlreadyActed />
          <p className="limits">
            This check can be wrong in both directions.
            {!result.checks.looked_up && result.links.length > 0 && " It hasn't opened the link or checked how old the website is."}
            {" "}If you're unsure, call the company on a number you find yourself.
          </p>
        </section>
      )}
    </div>
  );
}
