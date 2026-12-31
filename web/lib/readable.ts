import type { Spec } from "./api";

/** Codes and abbreviations that stay in capitals. */
const KEEP = new Set(
  ("UNC UNF UNEF UNJF NPT NPTF BSP ID OD ACME CNC EDM ASTM ASME ANSI AISI SAE ISO DIN JIS AMS NAS AN MS MIL STD QQ DFARS ITAR ROHS REACH " +
    "AL SS CRES HRC HRB HV RMS TIR FIM MMC LMC RFS PTFE PEEK ABS PVC UHMW HDPE FR UV RAL QPQ HVOF CARC PEM USA US II III IV VI VII VIII").split(" "),
);

/** Drawings are lettered in capitals. Turns "BREAK ALL SHARP EDGES .010 MAX" into "Break all sharp edges .010 max". */
export function readable(text: string): string {
  if (/[a-z]{3}/.test(text)) return text; // already in normal case
  const lower = text.replace(/\p{L}[\p{L}\p{N}.'-]*/gu, (word, at: number) => {
    const partOfNumber = /[\p{N}.]$/u.test(text.slice(0, at)) && !/^\s/.test(text.slice(at - 1, at));
    const plain = /^\p{Lu}{2}[\p{Lu}'-]*\.?$|^\p{Lu}{2}\.?$/u.test(word);
    return !plain || partOfNumber || word.split(/[-.]/).some((w) => KEEP.has(w)) ? word : word.toLowerCase();
  });
  return lower.replace(/^\p{Ll}/u, (c) => c.toUpperCase());
}

export const readableSpec = (spec: Spec): Spec => ({
  ...spec,
  part_name: spec.part_name && readable(spec.part_name),
  finish_treatment: spec.finish_treatment && readable(spec.finish_treatment),
  tolerances: spec.tolerances.map((t) => ({ ...t, feature: readable(t.feature) })),
  notes: spec.notes.map(readable),
});
