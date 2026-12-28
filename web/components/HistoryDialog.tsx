"use client";

import { useEffect, useState } from "react";
import { call, downloadPdf, money, type PastQuote } from "@/lib/api";
import Dialog from "./Dialog";

const day = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });

export default function HistoryDialog({ onClose }: { onClose: () => void }) {
  const [quotes, setQuotes] = useState<PastQuote[] | null>(null);
  const [error, setError] = useState("");
  const fail = (e: Error) => setError(e.message);
  useEffect(() => { call<PastQuote[]>("/api/quotes").then(setQuotes).catch(fail); }, []);

  return (
    <Dialog title="Past quotes" onClose={onClose}>
      {error && <p className="notice" role="alert">{error}</p>}
      {!quotes && !error && <p className="muted">Loading your quotes.</p>}
      {quotes?.length === 0 && <p>No quotes yet. The ones you create will show up here for everyone in your shop.</p>}
      {quotes && quotes.length > 0 && (
        <div className="scroll">
          <table className="history">
            <thead><tr><th scope="col">Date</th><th scope="col" className="wrap">Customer</th><th scope="col" className="wrap">Part</th><th scope="col">Quantity</th><th scope="col">Total</th><th scope="col">PDF</th></tr></thead>
            <tbody>
              {quotes.map((q) => (
                <tr key={q.number}>
                  <td>{day(q.date)}</td><td className="wrap">{q.customer || "No name"}</td><td className="wrap">{q.part}</td><td>{q.quantity}</td><td>{money(q.total)}</td>
                  <td><button type="button" className="link" aria-label={`Download ${q.number}`} onClick={() => downloadPdf(q.number).catch(fail)}>Download</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {quotes?.length === 100 && <p className="hint">Showing the 100 most recent.</p>}
    </Dialog>
  );
}
