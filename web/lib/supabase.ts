import { createClient } from "@supabase/supabase-js";

const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
if (!url || !key) throw new Error("Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY in web/.env.local.");

export const supabase = createClient(url, key);

/** An invite has to survive the trip to the email inbox and back, so it waits here. */
const INVITE = "quoteshop-invite";
export const invite = {
  get: () => localStorage.getItem(INVITE),
  set: (token: string) => localStorage.setItem(INVITE, token),
  clear: () => localStorage.removeItem(INVITE),
};
