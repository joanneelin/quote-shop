import { MAX_UPLOAD } from "./shrink";

export const FEATURES = {
  holes: "Plain holes",
  threaded_holes: "Threaded holes",
  pockets: "Pockets",
  slots: "Slots",
  chamfers_fillets: "Chamfers / fillets",
} as const;
export type FeatureKey = keyof typeof FEATURES;

export type Spec = {
  part_name: string | null;
  part_number: string | null;
  revision: string | null;
  units: "in" | "mm";
  material: string | null;
  material_key: string | null;
  stock_x: number | null;
  stock_y: number | null;
  stock_z: number | null;
  quantity: number | null;
  tolerances: { feature: string; plus: number; minus: number }[];
  tightest_tolerance: number | null;
  features: Record<FeatureKey, number> & { other: string[] };
  surface_finish: string | null;
  finish_treatment: string | null;
  notes: string[];
  uncertain_fields: string[];
};

export type Price = {
  rows: { quantity: number; unit: number; total: number; minimum: boolean }[];
  costs: { material: number; machining: number; finish: number; setup: number };
  minutes: number;
  markup_pct: number;
  steps: [string, string, string][];
};

export type Theme = "system" | "light" | "dark";
export type MaterialRow = {
  key: string;
  label: string;
  price_per_lb: number | null;
  density_lb_in3: number | null;
  mrr_in3_min: number | null;
};
export type SettingValues = {
  shop_name: string | null;
  hourly_rate: number | null;
  markup_pct: number | null;
  setup_minutes_default: number | null;
  minimum_order: number | null;
  lead_time_text: string | null;
};
/** Settings most shops leave alone. The API always sends the full set. */
export type Advanced = {
  feature_minutes: Record<FeatureKey | "other_each", number>;
  quantity_breaks: number[];
  finish_adders_per_part: Record<string, number>;
  tolerance_multipliers: { max_tol_in: number; multiplier: number }[];
};
export type Settings = {
  values: SettingValues;
  examples: { [K in keyof SettingValues]: NonNullable<SettingValues[K]> };
  materials: MaterialRow[];
  example_materials: MaterialRow[];
  advanced: Advanced | null; // null while the shop uses the starting values
  example_advanced: Advanced;
  material_options: { key: string; label: string }[];
  using_examples: string[];
};

/** What someone typed into Shop settings. Blank values fall back to the examples. */
export type Entered = SettingValues & { materials: MaterialRow[]; advanced?: Advanced | null };
export const entered = (s: Settings): Entered => ({ ...s.values, materials: s.materials, advanced: s.advanced });

/** `quote` is the full record the PDF is made from. The browser stores it as is; only similar.ts looks inside. */
export type PastQuote = {
  number: string; date: string; customer: string; part: string; quantity: number; total: number; quote: unknown;
};

export async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const unreachable = "The quoting service isn't responding. Check that it's running, then try again.";
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new Error(unreachable);
  }
  const body = await res.json().catch(() => null);
  if (res.ok && body !== null) return body as T;
  if (typeof body?.detail === "string") throw new Error(body.detail);
  if (Array.isArray(body?.detail)) throw new Error("One of the values isn't allowed. Check for negative numbers or blanks.");
  throw new Error(unreachable);
}

export const send = <T,>(path: string, body: unknown, signal?: AbortSignal) =>
  call<T>(path, { method: "POST", signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export async function upload<T>(path: string, file: File, settings?: Entered) {
  // The host turns away anything much bigger before our own message can be sent.
  if (file.size > MAX_UPLOAD) throw new Error("That file is over 4 MB. Upload a smaller one.");
  const form = new FormData();
  form.append("file", file);
  if (settings) form.append("settings", JSON.stringify(settings));
  return call<T>(path, { method: "POST", body: form });
}

export async function downloadPdf({ number, quote }: PastQuote) {
  const res = await fetch("/api/quotes/pdf", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(quote),
  }).catch(() => null);
  if (!res?.ok) throw new Error("The PDF couldn't be downloaded. Try again.");
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = `${number}.pdf`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export const money = (n: number) => n.toLocaleString("en-US", { style: "currency", currency: "USD" });

/** Light or dark is each person's choice, so it stays in their browser. */
export function savedTheme(): Theme {
  const t = document.documentElement.dataset.theme;
  return t === "light" || t === "dark" ? t : "system";
}

export function applyTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem("theme", theme);
  } catch {}
}
