"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { entered, send, upload, type Settings, type Spec } from "@/lib/api";
import { shrinkIfBig } from "@/lib/shrink";
import { openShop, saveShop } from "@/lib/storage";
import HistoryDialog from "./HistoryDialog";
import PricePanel from "./PricePanel";
import SettingsDialog from "./SettingsDialog";
import SpecForm from "./SpecForm";

type Drawing = { name: string; url: string; pdf: boolean };
type Extracted = { spec: Spec; mock: boolean };

export default function QuoteApp() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [open, setOpen] = useState<"settings" | "history" | null>(null);
  const [drawing, setDrawing] = useState<Drawing | null>(null);
  const [spec, setSpec] = useState<Spec | null>(null);
  const [mock, setMock] = useState(false);
  const [version, setVersion] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const run = useRef(0);

  const loadSettings = useCallback(() => {
    openShop()
      .then((shop) => send<Settings>("/api/settings", shop))
      .then((s) => {
        setSettings(s);
        setError("");
      })
      .catch((e: Error) => setError(e.message));
  }, []);
  useEffect(loadSettings, [loadSettings]);

  // Free the previous drawing's memory when it is replaced.
  useEffect(() => () => { if (drawing) URL.revokeObjectURL(drawing.url); }, [drawing]);

  async function read(file: File) {
    const mine = ++run.current;
    setBusy(true);
    setError("");
    setSpec(null);
    setDrawing({ name: file.name, url: URL.createObjectURL(file), pdf: /\.pdf$/i.test(file.name) });
    try {
      const out = await upload<Extracted>("/api/extract", await shrinkIfBig(file), settings ? entered(settings) : undefined);
      if (mine !== run.current) return;
      setSpec(out.spec);
      setMock(out.mock);
      setVersion((v) => v + 1);
    } catch (e) {
      if (mine !== run.current) return;
      setDrawing(null);
      setError((e as Error).message);
    } finally {
      if (mine === run.current) setBusy(false);
    }
  }

  async function useSample() {
    setError("");
    try {
      const res = await fetch("/api/sample");
      if (!res.ok) throw new Error();
      await read(new File([await res.blob()], "sample_bracket.pdf", { type: "application/pdf" }));
    } catch {
      setError("The sample drawing couldn't be loaded. Check that the quoting service is running.");
    }
  }

  function startOver() {
    run.current++;
    setBusy(false);
    setDrawing(null);
    setSpec(null);
    setError("");
  }

  const pick = () => picker.current?.click();

  return (
    <>
      <header className="topbar">
        <div className="brand">QuoteShop{settings?.values.shop_name && <span className="shop">{settings.values.shop_name}</span>}</div>
        <div className="actions">
          <button type="button" className="on-bar" disabled={!settings} onClick={() => setOpen("settings")}>Shop settings</button>
          <button type="button" className="on-bar" onClick={() => setOpen("history")}>Past quotes</button>
          {drawing && <button type="button" className="on-bar solid" onClick={startOver}>New quote</button>}
        </div>
      </header>
      <input
        ref={picker} type="file" hidden accept=".pdf,.png,.jpg,.jpeg,.webp"
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) read(file);
        }}
      />
      {error && (
        <div className="error" role="alert">
          <span>{error}</span>
          {!settings && <button type="button" onClick={loadSettings}>Try again</button>}
        </div>
      )}

      {!drawing ? (
        <main className="start">
          <h1>Upload a part drawing</h1>
          <p>Get a priced quote you can check and send. PDFs up to 4 MB, or a photo of any size.</p>
          <div
            className={dragging ? "drop over" : "drop"}
            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              const file = e.dataTransfer.files[0];
              if (file) read(file);
            }}
          >
            <button type="button" className="primary" onClick={pick}>Choose a drawing</button>
            <span className="muted">or drop it here</span>
          </div>
          <p className="hint">Drawings are read by Google&rsquo;s Gemini AI, and Google may use them to improve its products. Don&rsquo;t upload confidential ones.</p>
          <button type="button" className="link" onClick={useSample}>Try it with a sample bracket</button>
          {settings && !settings.values.shop_name && (
            <div className="setup">
              <div>
                <h2>Set up your shop</h2>
                <p className="muted">Add your shop name, rates and materials so quotes use your numbers. You can do this later.</p>
              </div>
              <button type="button" onClick={() => setOpen("settings")}>Set up shop</button>
            </div>
          )}
        </main>
      ) : (
        <main className="workspace">
          <section className="specs">
            <div className="part">
              <div className="preview">
                {drawing.pdf
                  ? <iframe title="Your drawing" src={`${drawing.url}#toolbar=0&navpanes=0&view=Fit`} />
                  // eslint-disable-next-line @next/next/no-img-element
                  : <img alt="Your drawing" src={drawing.url} />}
              </div>
              <div className="part-info">
                <h1>{spec ? spec.part_name || "Unnamed part" : "Reading your drawing"}</h1>
                <div className="muted">
                  {spec && [spec.part_number, spec.revision && `revision ${spec.revision}`].filter(Boolean).join(", ")}
                  <div className="filename">From {drawing.name}</div>
                </div>
                <div className="actions">
                  <a className="button" href={drawing.url} target="_blank" rel="noreferrer">Open full size</a>
                  <button type="button" onClick={pick}>Change drawing</button>
                </div>
              </div>
            </div>
            {busy && <p role="status" className="reading">Finding the material, sizes, tolerances and features. This usually takes a few seconds.</p>}
            {spec && mock && <p className="notice">Sample mode is on, so every upload shows the sample bracket&rsquo;s specs.</p>}
            {spec && settings && <SpecForm key={version} spec={spec} onChange={setSpec} materials={settings.material_options} />}
          </section>
          {spec && settings && <PricePanel key={version} spec={spec} settings={settings} />}
        </main>
      )}

      {open === "settings" && settings && <SettingsDialog settings={settings} onClose={() => setOpen(null)} onSaved={(s) => { saveShop(entered(s)); setSettings(s); }} />}
      {open === "history" && <HistoryDialog onClose={() => setOpen(null)} />}
    </>
  );
}
