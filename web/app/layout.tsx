import type { Metadata } from "next";
import { IBM_Plex_Mono, IBM_Plex_Sans } from "next/font/google";
import "./globals.css";

const sans = IBM_Plex_Sans({ subsets: ["latin"], weight: ["400", "600", "700"], variable: "--sans" });
const mono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["500", "700"], variable: "--mono" });

export const metadata: Metadata = {
  metadataBase: new URL("https://quote-shop.vercel.app"),
  title: { default: "QuoteShop: machining quotes from a drawing", template: "%s | QuoteShop" },
  description: "Upload a part drawing, check what the AI read, and send a machining quote priced with your shop's own rates.",
};

// Runs before the first paint so a saved dark theme doesn't flash white.
const themeScript = `try{document.documentElement.dataset.theme=localStorage.getItem("theme")||"system"}catch(e){}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
