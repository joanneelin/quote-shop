import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "About",
  description: "Why QuoteShop exists: most machine shops are small, and quoting is still slow work done by hand.",
};

export default function About() {
  return (
    <main>
      <section className="hero plain">
        <div className="hero-text">
          <h1>Small shops shouldn&rsquo;t lose an afternoon to quoting</h1>
          <p>Machine shops make parts for a living. Before they can make one, someone has to work out what to charge for it.</p>
        </div>
      </section>

      <section className="band about">
        <div className="prose">
          <h2>The problem</h2>
          <p>A customer sends a drawing and asks for a price. Someone at the shop reads it line by line: the material, the size, every hole, every tolerance. Then they estimate the machine time, look up what the metal costs, add setup and markup, and type it all into a quote.</p>
          <p>They do that work before they know if they&rsquo;ll get the job. If they don&rsquo;t, nobody pays them for it.</p>

          <h2>Why it&rsquo;s still done by hand</h2>
          <p>There isn&rsquo;t much automation in this part of the business yet. Quoting software exists, but plenty of shops still rely on a spreadsheet and one person who knows the numbers.</p>
          <p>It&rsquo;s also a hard thing to automate. Every drawing is laid out differently, and every shop has its own machines, rates and way of working. What&rsquo;s changed is that AI can now read a drawing well enough to do a useful first pass.</p>

          <h2>What QuoteShop does about it</h2>
          <p>It takes over the slow part, which is reading the drawing and doing the arithmetic. The judgment stays with the person who knows the shop.</p>
          <p>That&rsquo;s why the AI never sets a price. It fills in a form, you correct it, and the price comes from formulas and rates you can see. If a customer asks how you got to a number, you can show them.</p>

          <h2>Who made it</h2>
          <p>I&rsquo;m Joanne Lin. I study finance and computer science at Penn, in the Jerome Fisher Program in Management and Technology. Quoting sits right between the two: it&rsquo;s a pricing problem that starts with an engineering drawing.</p>
          <p>QuoteShop is an early project, and I&rsquo;d love to hear from people who quote parts for a living. If it gets one of your drawings wrong, or there&rsquo;s something your shop needs, email me at <a href="mailto:joanneln@wharton.upenn.edu">joanneln@wharton.upenn.edu</a>.</p>
        </div>
        <aside>
          <strong>83%</strong>
          <p>of US machine shops have fewer than 20 people.</p>
          <div className="share" aria-hidden="true"><i /></div>
          <p className="hint">That&rsquo;s 14,284 of 17,156 shops. Source: <a href="https://www.census.gov/programs-surveys/cbp.html">US Census Bureau, County Business Patterns, 2023</a>.</p>
        </aside>
      </section>

      <section className="band close">
        <h2>See it read a drawing</h2>
        <p>Use the sample bracket or upload one of your own.</p>
        <Link className="button light" href="/quote">Quote a part</Link>
      </section>
    </main>
  );
}
