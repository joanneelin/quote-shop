"use client";

import { useId, useState } from "react";

type Base = { label: string; unsure?: boolean };

export function Field({ label, unsure, children }: Base & { children: (id: string) => React.ReactNode }) {
  const id = useId();
  return (
    <div className={unsure ? "field unsure" : "field"}>
      <label htmlFor={id}>
        {label}
        {unsure && <span className="check"> (check this)</span>}
      </label>
      {children(id)}
    </div>
  );
}

export function TextField({ value, onChange, ...rest }: Base & { value: string | null; onChange: (v: string | null) => void }) {
  return <Field {...rest}>{(id) => <input id={id} value={value ?? ""} onChange={(e) => onChange(e.target.value || null)} />}</Field>;
}

const show = (n: number | null, decimals: number) => {
  if (n === null) return "";
  const fixed = n.toFixed(decimals);
  return Number(fixed) === n ? fixed : String(n);
};

/** Keeps what was typed as text, so "4." and "0.00" aren't rewritten mid-typing. */
export function NumberInput({
  id, value, onChange, decimals = 0, min = 0, placeholder, label,
}: {
  id?: string; value: number | null; onChange: (v: number | null) => void;
  decimals?: number; min?: number; placeholder?: string; label?: string;
}) {
  const [text, setText] = useState(show(value, decimals));
  const [bad, setBad] = useState(false);
  return (
    <input
      id={id} aria-label={label} aria-invalid={bad || undefined} placeholder={placeholder}
      inputMode={decimals ? "decimal" : "numeric"} value={text}
      onChange={(e) => {
        const raw = e.target.value;
        const n = Number(raw.replace(/[$,%\s]/g, ""));
        const ok = raw.trim() !== "" && Number.isFinite(n) && n >= min && (decimals > 0 || Number.isInteger(n));
        setText(raw);
        setBad(raw.trim() !== "" && !ok);
        onChange(ok ? n : null);
      }}
    />
  );
}

export function NumberField({
  label, unsure, ...rest
}: Base & { value: number | null; onChange: (v: number | null) => void; decimals?: number; min?: number; placeholder?: string }) {
  return <Field label={label} unsure={unsure}>{(id) => <NumberInput id={id} {...rest} />}</Field>;
}
