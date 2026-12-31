import Link from "next/link";
import "./site.css";

export default function SiteLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="site">
      <header className="site-head">
        <Link className="brand" href="/">QuoteShop</Link>
        <nav>
          <Link href="/about">About</Link>
          <Link className="button light" href="/quote">Quote a part</Link>
        </nav>
      </header>
      {children}
      <footer className="site-foot">
        <div>
          <strong>QuoteShop</strong>
          <p>Machining quotes from a part drawing.</p>
        </div>
        <nav aria-label="Footer">
          <Link href="/quote">Quote a part</Link>
          <Link href="/about">About</Link>
          <a href="mailto:joanneln@wharton.upenn.edu">Contact</a>
        </nav>
      </footer>
    </div>
  );
}
