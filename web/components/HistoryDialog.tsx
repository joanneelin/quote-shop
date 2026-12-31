"use client";

import { useState } from "react";
import { downloadPdf, money } from "@/lib/api";
import { pastQuotes } from "@/lib/storage";
import Dialog from "./Dialog";

const day = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });

export default function HistoryDialog({ onClose }: { onClose: () => void }) {
  const [quotes] = useState(pastQuotes);
  const [error, setError] = useState("");
  const fail = (e: Error) => setError(e.message);

  return (
    <Dialog title="Past quotes" onClose={onClose}>
      {error && <p className="notice" role="alert">{error}</p>}
      {quotes.length === 0 && <p>No quotes yet. The ones you create will show up here.</p>}
      {quotes.length > 0 && (
        <div className="scroll">
          <table className="history">
            <thead><tr><th scope="col">Date</th><th scope="col" className="wrap">Customer</th><th scope="col" className="wrap">Part</th><th scope="col">Quantity</th><th scope="col">Total</th><th scope="col">PDF</th></tr></thead>
            <tbody>
              {quotes.map((q) => (
                <tr key={q.number}>
                  <td>{day(q.date)}</td><td className="wrap">{q.customer || "No name"}</td><td className="wrap">{q.part}</td>
                  <td>{q.quantity}<span className="phone-only"> {q.quantity === 1 ? "part" : "parts"}</span></td><td>{money(q.total)}</td>
                  <td><button type="button" className="link" aria-label={`Download ${q.number}`} onClick={() => downloadPdf(q).catch(fail)}>Download</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="hint">Quotes are saved in this browser, on this device. Clearing your browsing data removes them, so download the PDFs you need.</p>
    </Dialog>
  );
}
