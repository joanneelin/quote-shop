"use client";

import { useEffect, useRef, useState } from "react";
import { applyTheme, savedTheme, send, upload, type MaterialRow, type Settings, type SettingValues, type Theme } from "@/lib/api";
import AdvancedSettings, { fromDraft, toDraft } from "./AdvancedSettings";
import { Field, NumberField, NumberInput } from "./fields";

type Row = MaterialRow & { id: number };
let nextId = 0;
const withId = (r: MaterialRow): Row => ({ ...r, id: nextId++ });
const blank = (): Row => withId({ key: "", label: "", price_per_lb: null, density_lb_in3: null, mrr_in3_min: null });
/** Same materials and numbers, ignoring row ids. */
const same = (a: MaterialRow[], b: MaterialRow[]) => {
  const plain = (rows: MaterialRow[]) => JSON.stringify(rows.map((r) => [r.label, r.price_per_lb, r.density_lb_in3, r.mrr_in3_min]));
  return plain(a) === plain(b);
};
const COLUMNS = [["price_per_lb", "Price per lb ($)"], ["density_lb_in3", "Density (lb/in³)"], ["mrr_in3_min", "Removal rate (in³/min)"]] as const;

export default function SettingsDialog({ settings, onClose, onSaved }: {
  settings: Settings; onClose: () => void; onSaved: (s: Settings) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const [values, setValues] = useState(settings.values);
  const [before] = useState(savedTheme);
  const [theme, setTheme] = useState<Theme>(before);
  const [rows, setRows] = useState<Row[]>(() => (settings.materials.length ? settings.materials : settings.example_materials).map(withId));
  const [advanced, setAdvanced] = useState(() => toDraft(settings.advanced ?? settings.example_advanced));
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);
  useEffect(() => { if (!dialog.current?.open) dialog.current?.showModal(); }, []);

  const set = <K extends keyof SettingValues>(k: K, v: SettingValues[K]) => setValues((s) => ({ ...s, [k]: v }));
  const edit = (id: number, change: Partial<MaterialRow>) => setRows((rs) => rs.map((r) => (r.id === id ? { ...r, ...change } : r)));
  const text = (k: "shop_name" | "lead_time_text", label: string) => (
    <Field label={label}>{(id) => <input id={id} value={values[k] ?? ""} placeholder={settings.examples[k]} onChange={(e) => set(k, e.target.value || null)} />}</Field>
  );
  const number = (k: "hourly_rate" | "markup_pct" | "setup_minutes_default" | "minimum_order", label: string) => (
    <NumberField label={label} value={values[k]} decimals={2} placeholder={String(settings.examples[k])} onChange={(v) => set(k, v)} />
  );

  async function importFile(file: File) {
    try {
      const r = await upload<{ materials: MaterialRow[]; problems: string[] }>("/api/materials/import", file);
      if (r.materials.length) setRows(r.materials.map(withId));
      const count = `${r.materials.length} ${r.materials.length === 1 ? "material" : "materials"}`;
      setMessage([r.materials.length ? `Loaded ${count}. Save to keep them.` : "", ...r.problems].filter(Boolean).join(" "));
    } catch (e) {
      setMessage((e as Error).message);
    }
  }

  async function save() {
    const bad = dialog.current?.querySelector("[aria-invalid]");
    if (bad) {
      bad.closest("details")?.setAttribute("open", "");
      setMessage("Fix the numbers outlined in red first.");
      return;
    }
    setSaving(true);
    try {
      const filled = rows.filter((r) => r.label.trim() || COLUMNS.some(([k]) => r[k] !== null)).map(({ id: _id, ...r }) => r);
      onSaved(await send<Settings>("/api/settings", {
        ...values,
        materials: same(filled, settings.example_materials) ? [] : filled,
        advanced: fromDraft(advanced, settings.example_advanced),
      }));
      applyTheme(theme);
      dialog.current?.close();
    } catch (e) {
      setMessage((e as Error).message);
      setSaving(false);
    }
  }

  return (
    <dialog ref={dialog} aria-labelledby="settings-title" onClose={() => { if (!saving) applyTheme(before); onClose(); }}>
      <form onSubmit={(e) => { e.preventDefault(); save(); }}>
        <h2 id="settings-title">Shop settings</h2>
        <p className="muted">Anything left blank uses the gray example value. Your settings are saved in this browser, on this device.</p>
        <fieldset className="themes">
          <legend>Appearance</legend>
          {(["system", "light", "dark"] as const).map((t) => (
            <label key={t}>
              <input type="radio" name="theme" checked={theme === t} onChange={() => { setTheme(t); applyTheme(t); }} />
              {{ system: "Match my computer", light: "Light", dark: "Dark" }[t]}
            </label>
          ))}
        </fieldset>
        <div className="grid">
          {text("shop_name", "Shop name")}
          {number("hourly_rate", "Hourly rate ($)")}
          {number("markup_pct", "Markup (%)")}
          {number("setup_minutes_default", "Setup time (minutes)")}
          {number("minimum_order", "Minimum order ($)")}
          {text("lead_time_text", "Lead time")}
        </div>
        <div className="materials">
          <h3>Materials</h3>
          <p className="muted">{rows.length === 0
            ? "With nothing listed here, quotes use the starting list."
            : "A list to start from. The prices are rough, so change them to what you pay."}</p>
          <div className="scroll">
            <table>
              <thead><tr><th scope="col">Material</th>{COLUMNS.map(([k, l]) => <th key={k} scope="col">{l}</th>)}<th scope="col"><span className="sr">Remove</span></th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td><input aria-label="Material name" value={r.label} onChange={(e) => edit(r.id, { label: e.target.value })} /></td>
                    {COLUMNS.map(([k, l]) => <td key={k}><NumberInput label={l} decimals={3} value={r[k]} onChange={(v) => edit(r.id, { [k]: v })} /></td>)}
                    <td><button type="button" aria-label={`Remove ${r.label || "this row"}`} onClick={() => setRows((rs) => rs.filter((x) => x.id !== r.id))}>Remove</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="actions">
            <button type="button" onClick={() => setRows((rs) => [...rs, blank()])}>Add a material</button>
            <button type="button" onClick={() => picker.current?.click()}>Upload a spreadsheet</button>
            <a href="/api/materials/template" download>Download a template</a>
          </div>
          <input ref={picker} type="file" hidden accept=".csv,.xlsx" onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) importFile(file);
          }} />
        </div>
        <AdvancedSettings draft={advanced} examples={settings.example_advanced} onChange={setAdvanced} />
        {message && <p className="notice" role="status">{message}</p>}
        <div className="actions end">
          <button type="button" onClick={() => dialog.current?.close()}>Cancel</button>
          <button type="submit" className="primary" disabled={saving}>{saving ? "Saving" : "Save settings"}</button>
        </div>
      </form>
    </dialog>
  );
}
