"use client";

import { useState } from "react";
import { FEATURES, type Advanced, type FeatureKey } from "@/lib/api";
import { Field, NumberField, NumberInput } from "./fields";

const MINUTES = { ...FEATURES, other_each: "Anything else" } as Record<FeatureKey | "other_each", string>;
type MinuteKey = keyof typeof MINUTES;

/** The form while it's being typed in, when values can still be blank. */
export type Draft = {
  minutes: Record<MinuteKey, number | null>;
  breaks: string;
  finishes: { id: number; name: string; cost: number | null }[];
  tiers: { id: number; max: number | null; times: number | null }[];
};

let nextId = 0;
export const toDraft = (a: Advanced): Draft => ({
  minutes: a.feature_minutes,
  breaks: a.quantity_breaks.join(", "),
  finishes: Object.entries(a.finish_adders_per_part).map(([name, cost]) => ({ id: nextId++, name, cost })),
  tiers: a.tolerance_multipliers.map((t) => ({ id: nextId++, max: t.max_tol_in, times: t.multiplier })),
});

/** Blank times and quantities go back to the starting values. Throws a message for anything half filled in. */
export function fromDraft(d: Draft, examples: Advanced): Advanced {
  const breaks = d.breaks.split(/[,\s]+/).filter(Boolean).map(Number);
  if (breaks.some((n) => !Number.isInteger(n) || n < 1 || n > 1_000_000)) throw new Error("Quantities to price should be whole numbers with commas between them, like 1, 10, 25.");
  if (breaks.length > 12) throw new Error("List up to 12 quantities to price.");

  const finishes: Record<string, number> = {};
  for (const { name, cost } of d.finishes) {
    const key = name.trim().toLowerCase();
    if (!key && cost === null) continue;
    if (!key || cost === null) throw new Error("Each finish needs a name and a price.");
    if (key in finishes) throw new Error(`"${name.trim()}" is in the finishes twice.`);
    finishes[key] = cost;
  }

  const tiers = d.tiers.filter((t) => t.max !== null || t.times !== null);
  if (tiers.some((t) => !t.max || !t.times)) throw new Error("Each tolerance row needs a tolerance and a multiplier above zero.");

  const minutes = Object.fromEntries((Object.keys(MINUTES) as MinuteKey[]).map((k) => [k, d.minutes[k] ?? examples.feature_minutes[k]]));
  return {
    feature_minutes: minutes as Advanced["feature_minutes"],
    quantity_breaks: breaks.length ? [...new Set(breaks)].sort((a, b) => a - b) : examples.quantity_breaks,
    finish_adders_per_part: finishes,
    tolerance_multipliers: tiers.map((t) => ({ max_tol_in: t.max!, multiplier: t.times! })).sort((a, b) => a.max_tol_in - b.max_tol_in),
  };
}

export default function AdvancedSettings({ draft, examples, onChange }: {
  draft: Draft; examples: Advanced; onChange: (d: Draft) => void;
}) {
  const [resets, setResets] = useState(0);
  const set = (change: Partial<Draft>) => onChange({ ...draft, ...change });
  const finish = (id: number, change: object) => set({ finishes: draft.finishes.map((f) => (f.id === id ? { ...f, ...change } : f)) });
  const tier = (id: number, change: object) => set({ tiers: draft.tiers.map((t) => (t.id === id ? { ...t, ...change } : t)) });

  return (
    <details className="advanced">
      <summary>Machining times, finishes, tolerances and quantities</summary>
      <div className="stack" key={resets}>
        <div className="stack tight">
          <h3>Minutes for each feature</h3>
          <div className="grid">
            {(Object.keys(MINUTES) as MinuteKey[]).map((k) => (
              <NumberField key={k} label={MINUTES[k]} decimals={2} value={draft.minutes[k]} placeholder={String(examples.feature_minutes[k])}
                onChange={(v) => set({ minutes: { ...draft.minutes, [k]: v } })} />
            ))}
          </div>
        </div>
        <Field label="Quantities to price">{(id) => (
          <input id={id} value={draft.breaks} placeholder={examples.quantity_breaks.join(", ")} onChange={(e) => set({ breaks: e.target.value })} />
        )}</Field>
        <div className="stack tight">
          <h3>Finishes</h3>
          <p className="muted">Added to each part when the drawing calls for the finish.</p>
          <table className="finishes">
            <thead><tr><th scope="col">Finish</th><th scope="col">Price per part ($)</th><th scope="col"><span className="sr">Remove</span></th></tr></thead>
            <tbody>
              {draft.finishes.map((f) => (
                <tr key={f.id}>
                  <td><input aria-label="Finish name" value={f.name} onChange={(e) => finish(f.id, { name: e.target.value })} /></td>
                  <td><NumberInput label="Price per part" decimals={2} value={f.cost} onChange={(v) => finish(f.id, { cost: v })} /></td>
                  <td><button type="button" aria-label={`Remove ${f.name || "this finish"}`} onClick={() => set({ finishes: draft.finishes.filter((x) => x.id !== f.id) })}>Remove</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="actions"><button type="button" onClick={() => set({ finishes: [...draft.finishes, { id: nextId++, name: "", cost: null }] })}>Add a finish</button></div>
        </div>
        <div className="stack tight">
          <h3>Tight tolerances</h3>
          <p className="muted">Machining time is multiplied when the tightest tolerance is this small or smaller.</p>
          <table>
            <thead><tr><th scope="col">Tolerance (± in)</th><th scope="col">Multiply time by</th><th scope="col"><span className="sr">Remove</span></th></tr></thead>
            <tbody>
              {draft.tiers.map((t) => (
                <tr key={t.id}>
                  <td><NumberInput label="Tolerance in inches" decimals={4} value={t.max} onChange={(v) => tier(t.id, { max: v })} /></td>
                  <td><NumberInput label="Multiply time by" decimals={2} value={t.times} onChange={(v) => tier(t.id, { times: v })} /></td>
                  <td><button type="button" aria-label={`Remove the ${t.max ?? "blank"} tolerance`} onClick={() => set({ tiers: draft.tiers.filter((x) => x.id !== t.id) })}>Remove</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="actions"><button type="button" onClick={() => set({ tiers: [...draft.tiers, { id: nextId++, max: null, times: null }] })}>Add a tolerance</button></div>
        </div>
        <div className="actions"><button type="button" onClick={() => { onChange(toDraft(examples)); setResets((n) => n + 1); }}>Put these back to the starting values</button></div>
      </div>
    </details>
  );
}
