import { downloadPdf, money, type PastQuote, type Settings, type Spec } from "@/lib/api";
import { day } from "@/lib/day";
import { EXAMPLES } from "@/lib/examples";
import { similarQuotes, type Similar } from "@/lib/similar";

/** How a past price compares with today's. Only fair when both are for the same quantity. */
function compare(s: Similar, unit: number, quantity: number) {
  if (s.quantity !== quantity) return "";
  const percent = Math.round((s.unit / unit - 1) * 100);
  return percent === 0 ? "About the same as now" : `${Math.abs(percent)}% ${percent < 0 ? "lower" : "higher"} than now`;
}

export default function SimilarQuotes({ spec, settings, quotes, sample, unit, quantity, onError }: {
  spec: Spec; settings: Settings; quotes: PastQuote[]; sample: boolean; unit: number; quantity: number; onError: (e: Error) => void;
}) {
  const examples = sample && quotes.length === 0;
  const similar = similarQuotes(spec, settings.material_options, examples ? EXAMPLES : quotes);
  return (
    <div>
      <h3>Similar past quotes</h3>
      {examples && similar.length > 0 && <p className="hint">These are made-up examples. Your own past quotes show up here once you have some.</p>}
      {similar.length === 0 && <p className="hint">{quotes.length || examples ? "None yet for this material and size." : "Once you've made some quotes, ones with a similar material and size show up here."}</p>}
      <ul className="similar">
        {similar.map((s) => (
          <li key={s.past.number}>
            <div>
              <strong>{s.past.part}{examples && <> <em className="tag">Example</em></>}</strong>
              {!examples && <span>{[s.samePart && "Same part number", s.past.customer, day(s.past.date)].filter(Boolean).join(", ")}</span>}
              <span>{s.material}, {s.size.map((n) => Number(n.toFixed(3))).join(" × ")} in</span>
              {!examples && <button type="button" className="link" aria-label={`Download ${s.past.number}`} onClick={() => downloadPdf(s.past).catch(onError)}>Download PDF</button>}
            </div>
            <div className="was">
              <b>{money(s.unit)}</b>
              <span>each for {s.quantity}</span>
              <span>{compare(s, unit, quantity)}</span>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
