import Link from "next/link";
import Bracket from "@/components/Bracket";

// Everything shown here is the sample bracket (fixtures/sample_spec_bracket.json) priced with the example shop settings.
const READ = [
  ["Material", "AL 6061-T6"],
  ["Size", "4.000 × 2.000 × 0.750 in"],
  ["Tightest tolerance", "±0.001 in"],
  ["Finish", "Anodize clear, Type II"],
  ["Quantity", "25"],
];
const PRICES = [
  ["1", "$150.00", "$150.00"],
  ["10", "$69.92", "$699.20"],
  ["25", "$64.79", "$1,619.75"],
  ["100", "$62.23", "$6,223.00"],
];
const COSTS: [string, number, string][] = [
  ["Machining", 38.93, "24.59 minutes at $95 an hour"],
  ["Markup", 10.8, "20% on top of the costs"],
  ["Finish", 8, "Anodizing, per part"],
  ["Material", 4.22, "0.937 lb of aluminum at $4.50 a pound"],
  ["Setup", 2.85, "45 minutes, split across 25 parts"],
];

export default function Home() {
  return (
    <main>
      <section className="hero">
        <div className="hero-text">
          <h1>Turn a part drawing into a quote you can send</h1>
          <p>QuoteShop reads the drawing, you check what it found, and your shop&rsquo;s own rates set the price.</p>
          <div className="actions">
            <Link className="button light" href="/quote">Quote a part</Link>
            <a className="button on-bar" href="#example">See an example</a>
          </div>
        </div>
        <div className="hero-art">
          <Bracket />
          <div className="tag">
            <span>Mounting bracket, 25 parts</span>
            <strong>$1,619.75</strong>
            <span>$64.79 each</span>
          </div>
        </div>
      </section>

      <section className="band" id="example">
        <h2>One bracket, from drawing to price</h2>
        <p className="lead">This is the sample part in the app, priced with example shop rates.</p>
        <div className="flow">
          <div>
            <h3>It reads the drawing</h3>
            <p>Upload a PDF or a photo. AI pulls out the details you&rsquo;d normally type in yourself.</p>
            <dl className="facts">
              {READ.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
            </dl>
          </div>
          <div>
            <h3>You check it</h3>
            <p>Anything the AI wasn&rsquo;t sure about is marked. Fix it, and the price updates.</p>
            <div className="flag">
              <strong>Features: check this</strong>
              <ul><li>5 plain holes</li><li>2 threaded holes</li><li>1 pocket</li><li>4 chamfers or fillets</li></ul>
            </div>
          </div>
          <div>
            <h3>You send the quote</h3>
            <p>Get a PDF with your shop&rsquo;s name on it, plus an email ready to paste.</p>
            <table>
              <thead><tr><th scope="col">Quantity</th><th scope="col">Each</th><th scope="col">Total</th></tr></thead>
              <tbody>{PRICES.map(([q, unit, total]) => <tr key={q} className={q === "25" ? "on" : undefined}><th scope="row">{q}</th><td>{unit}</td><td>{total}</td></tr>)}</tbody>
            </table>
            <p className="hint">One part costs $150 because this shop has a minimum order.</p>
          </div>
        </div>
      </section>

      <section className="band math">
        <div>
          <h2>Where the $64.79 comes from</h2>
          <p className="lead">The AI never picks a price. It only reads the drawing. The rest is ordinary math using numbers the shop controls, and the app shows every step.</p>
          <p>Change your hourly rate, markup, setup time or material prices, and every quote follows.</p>
        </div>
        <div>
          <ul className="bars">
            {COSTS.map(([name, cost, why]) => (
              <li key={name}>
                <span><b>{name}</b> <span className="muted">{why}</span></span>
                <strong>${cost.toFixed(2)}</strong>
                <i style={{ width: `${(cost / COSTS[0][1]) * 100}%` }} />
              </li>
            ))}
          </ul>
          <p className="hint">Per part, for 25 parts. Lines are rounded, so they add up to a cent more.</p>
        </div>
      </section>

      <section className="band">
        <h2>Before you use it</h2>
        <dl className="know">
          <div><dt>Check every quote</dt><dd>AI can misread a drawing. Treat the result as a first draft and look it over before it goes to a customer.</dd></div>
          <div><dt>Put in your own rates</dt><dd>It starts with example numbers so you can try it. Add your shop&rsquo;s rates and materials before you send anything.</dd></div>
          <div><dt>Skip confidential drawings</dt><dd>Drawings are read by Google&rsquo;s Gemini AI, and Google may use them to improve its products.</dd></div>
          <div><dt>Your quotes stay with you</dt><dd>Shop settings and past quotes are saved in your browser. Clearing your browser data removes them.</dd></div>
        </dl>
      </section>

      <section className="band close">
        <h2>Try it on a part you&rsquo;ve already quoted</h2>
        <p>You&rsquo;ll see quickly how close it gets.</p>
        <Link className="button light" href="/quote">Quote a part</Link>
      </section>
    </main>
  );
}
