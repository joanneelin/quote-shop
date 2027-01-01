import type { PastQuote, Settings, Spec } from "./api";

/** The parts of a saved quote used for comparing. Sizes are always in inches here. */
type Saved = {
  spec: { part_number: string | null };
  breakdown: {
    material_key: string; material_label: string;
    part_x_in: number; part_y_in: number; part_z_in: number;
    lines: { quantity: number; unit_price: number; minimum_applied: boolean }[];
  };
};
export type Similar = {
  past: PastQuote;
  samePart: boolean;
  material: string;
  size: [number, number, number];
  quantity: number;
  unit: number;
};

const LIMIT = 1.25; // each side within 25%
const plain = (s: string | null | undefined) => (s ?? "").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
/** Biggest side first, so it doesn't matter which way round a part was drawn. */
const sorted = (size: number[]) => [...size].sort((a, b) => b - a);

/** Rounded like the API does it: up to the next cent when the minimum order set the price. */
function cents(line: Saved["breakdown"]["lines"][number]) {
  const exact = Number((line.unit_price * 100).toFixed(4));
  return (line.minimum_applied ? Math.ceil(exact) : Math.round(exact)) / 100;
}

/**
 * Past quotes worth looking at for this part: the same part number, or the same material
 * and about the same size. Closest first, then newest.
 */
export function similarQuotes(spec: Spec, materials: Settings["material_options"], quotes: PastQuote[], max = 3): Similar[] {
  const inch = spec.units === "mm" ? 25.4 : 1;
  const size = sorted([spec.stock_x, spec.stock_y, spec.stock_z].map((n) => (n ?? 0) / inch));
  const label = plain(materials.find((m) => m.key === spec.material_key)?.label);
  const number = plain(spec.part_number);

  const found: (Similar & { off: number })[] = [];
  for (const past of quotes) {
    const q = past.quote as Partial<Saved> | null;
    const b = q?.breakdown;
    const line = b?.lines?.find((l) => l.quantity === spec.quantity) ?? b?.lines?.find((l) => l.quantity === past.quantity);
    if (!b || !line) continue; // saved by a version that kept something else

    const dims: Similar["size"] = [b.part_x_in, b.part_y_in, b.part_z_in];
    const ratios = sorted(dims).map((n, i) => Math.max(n / size[i], size[i] / n));
    const samePart = number !== "" && number === plain(q?.spec?.part_number);
    const sameMaterial = b.material_key === spec.material_key || (label !== "" && label === plain(b.material_label));
    if (!samePart && !(sameMaterial && ratios.every((r) => r <= LIMIT))) continue;

    found.push({
      past, samePart, material: b.material_label, size: dims, quantity: line.quantity, unit: cents(line),
      off: samePart ? 0 : ratios.reduce((sum, r) => sum + r, 0),
    });
  }
  // Quotes are stored newest first and sorting keeps that order for ties.
  return found.sort((a, b) => a.off - b.off).slice(0, max).map(({ off: _off, ...s }) => s);
}
