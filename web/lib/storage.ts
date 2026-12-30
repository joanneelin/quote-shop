import { call, type Entered, type PastQuote } from "./api";

/** There are no accounts: shop settings and past quotes stay in this browser and nowhere else. */
const SHOP = "quoteshop-shop";
const QUOTES = "quoteshop-quotes";

function read<T>(key: string): T | null {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null");
  } catch {
    return null;
  }
}

function write(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    throw new Error("Your browser wouldn't save this. Its storage may be full or turned off, as in some private windows.");
  }
}

export const savedShop = () => read<Entered>(SHOP);
export const saveShop = (shop: Entered) => write(SHOP, shop);

/** Newest first. */
export const pastQuotes = () => read<PastQuote[]>(QUOTES) ?? [];
export const addQuote = (q: PastQuote) => write(QUOTES, [q, ...pastQuotes()]);

/** Today's date where the shop is, and the next free number for it. */
export function nextQuote() {
  const now = new Date();
  const [y, m, d] = [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((n) => String(n).padStart(2, "0"));
  const prefix = `Q-${y}${m}${d}-`;
  const used = pastQuotes().filter((q) => q.number.startsWith(prefix)).map((q) => Number(q.number.slice(prefix.length)));
  return { today: `${y}-${m}-${d}`, number: prefix + String(Math.max(0, ...used) + 1).padStart(3, "0") };
}

/** The saved shop, or the starting point for a browser that hasn't been here before. */
export async function openShop(): Promise<Entered> {
  const saved = savedShop();
  if (saved) return saved;
  const start = await call<{ settings: Entered; quotes: PastQuote[] }>("/api/start");
  if (start.quotes.length && !pastQuotes().length) write(QUOTES, start.quotes.reverse());
  return start.settings;
}
