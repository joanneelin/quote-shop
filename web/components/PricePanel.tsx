"use client";

import { useEffect, useRef, useState } from "react";
import { downloadPdf, entered, money, send, type PastQuote, type Price, type Settings, type Spec } from "@/lib/api";
import { addQuote, nextQuote, pastQuotes } from "@/lib/storage";
import { Field } from "./fields";
import SimilarQuotes from "./SimilarQuotes";

type Priced = { missing: string[]; price: Price | null };

export default function PricePanel({ spec, settings, sample }: { spec: Spec; settings: Settings; sample: boolean }) {
  const [result, setResult] = useState<Priced | null>(null);
  const [stale, setStale] = useState(true);
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [quote, setQuote] = useState<{ saved: PastQuote; email: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const [copied, setCopied] = useState(false);
  const [earlier] = useState(pastQuotes); // read once, so a quote made here isn't listed as similar to itself
  const inputs = useRef(0);

  // Reprice shortly after the last edit. A quote made from older inputs is cleared.
  useEffect(() => {
    inputs.current++;
    setStale(true);
    setQuote(null);
    const abort = new AbortController();
    const timer = setTimeout(() => {
      send<Priced>("/api/price", { spec, settings: entered(settings) }, abort.signal)
        .then((r) => { setResult(r); setError(""); setStale(false); })
        .catch((e: Error) => { if (!abort.signal.aborted) { setResult(null); setError(e.message); } });
    }, 250);
    return () => { clearTimeout(timer); abort.abort(); };
  }, [spec, settings]);

  async function create() {
    if (document.querySelector(".specs [aria-invalid]")) {
      setError("Fix the numbers outlined in red before creating a quote.");
      return;
    }
    const mine = inputs.current;
    setSaving(true);
    setError("");
    try {
      const q = await send<{ saved: PastQuote; email: string }>("/api/quotes", {
        spec, settings: entered(settings), customer_name: name, ...nextQuote(),
      });
      addQuote(q.saved);
      if (mine === inputs.current) { setQuote(q); setCopied(false); }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  // Without a quantity there is no total to quote.
  const missing = result ? [...result.missing, ...(spec.quantity ? [] : ["Quantity"])] : [];
  const price = missing.length ? null : result?.price;
  const main = price && (price.rows.find((r) => r.quantity === spec.quantity) ?? price.rows[0]);

  return (
    <aside className="price" aria-busy={stale}>
      {error && <p className="notice" role="alert">{error}</p>}
      {!result && !error && <p className="muted">Working out the price.</p>}
      {missing.length > 0 && (
        <div role="status">
          <h2>No price yet</h2>
          <p>Fill in {missing.join(", ").toLowerCase()} to see one.</p>
        </div>
      )}
      {price && main && (
        <>
          <div className="headline">
            <div className="muted">Quote for {main.quantity} {main.quantity === 1 ? "part" : "parts"}</div>
            <div className="total" aria-live="polite">{money(main.total)}</div>
            <div className="muted">{money(main.unit)} each</div>
          </div>
          <table>
            <thead><tr><th scope="col">Quantity</th><th scope="col">Unit price</th><th scope="col">Total</th></tr></thead>
            <tbody>
              {price.rows.map((r) => (
                <tr key={r.quantity} className={r === main ? "on" : undefined}>
                  <th scope="row">{r.quantity}{r.minimum && "*"}</th><td>{money(r.unit)}</td><td>{money(r.total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {price.rows.some((r) => r.minimum) && <p className="hint">* Your minimum order applies.</p>}
          <SimilarQuotes spec={spec} settings={settings} quotes={earlier} sample={sample} unit={main.unit} quantity={main.quantity} onError={(e) => setError(e.message)} />
          <div>
            <h3>Cost per part, before markup</h3>
            <dl className="costs">
              <div><dt>Material</dt><dd>{money(price.costs.material)}</dd></div>
              <div><dt>Machining, {price.minutes.toFixed(1)} min</dt><dd>{money(price.costs.machining)}</dd></div>
              <div><dt>Finish</dt><dd>{money(price.costs.finish)}</dd></div>
              <div><dt>Setup, once per order</dt><dd>{money(price.costs.setup)}</dd></div>
              <div><dt>Markup</dt><dd>{price.markup_pct}%</dd></div>
            </dl>
          </div>
          <details>
            <summary>How this was calculated</summary>
            <ol className="steps">
              {price.steps.map(([step, how, value]) => <li key={step}><strong>{step}</strong><span>{how}</span>{value && <b>{value}</b>}</li>)}
            </ol>
          </details>
          {settings.using_examples.length > 0 && (
            <p className="notice">Still using example values for {settings.using_examples.join(", ").toLowerCase()}. Add yours in Shop settings before sending a real quote.</p>
          )}
          {quote ? (
            <div className="done" role="status">
              <h3>Quote {quote.saved.number} is ready</h3>
              <button type="button" className="primary" onClick={() => downloadPdf(quote.saved).catch((e: Error) => setError(e.message))}>Download PDF</button>
              <Field label="Email to copy and send with it">{(id) => <textarea id={id} rows={9} readOnly value={quote.email} />}</Field>
              <button type="button" onClick={() => navigator.clipboard.writeText(quote.email).then(() => setCopied(true), () => setCopied(false))}>
                {copied ? "Copied" : "Copy email"}
              </button>
            </div>
          ) : (
            <form className="customer" onSubmit={(e) => { e.preventDefault(); create(); }}>
              <Field label="Customer name (optional)">{(id) => <input id={id} value={name} autoComplete="off" onChange={(e) => setName(e.target.value)} />}</Field>
              <button type="submit" className="primary" disabled={saving || stale}>{saving ? "Creating quote" : "Create quote"}</button>
            </form>
          )}
        </>
      )}
    </aside>
  );
}
