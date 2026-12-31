import type { Metadata } from "next";
import QuoteApp from "@/components/QuoteApp";

export const metadata: Metadata = { title: "Quote a part" };

export default function Page() {
  return <QuoteApp />;
}
