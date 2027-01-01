"use client";

import { FEATURES, type FeatureKey, type Settings, type Spec } from "@/lib/api";
import { Field, NumberField, TextField } from "./fields";

type Props = { spec: Spec; onChange: (s: Spec) => void; materials: Settings["material_options"] };

export default function SpecForm({ spec, onChange, materials }: Props) {
  const set = <K extends keyof Spec>(key: K, value: Spec[K]) => onChange({ ...spec, [key]: value });
  const unsure = (name: string) => spec.uncertain_fields.some((f) => f === name || f.startsWith(`${name}.`));
  const keys = Object.keys(FEATURES) as FeatureKey[];
  const featuresUnsure = unsure("features");
  const known = materials.some((m) => m.key === spec.material_key);
  const text = (key: "part_name" | "part_number" | "revision" | "finish_treatment" | "surface_finish", label: string) => (
    <TextField label={label} unsure={unsure(key)} value={spec[key]} onChange={(v) => set(key, v)} />
  );
  const size = (key: "stock_x" | "stock_y" | "stock_z", label: string) => (
    <NumberField label={`${label} (${spec.units})`} unsure={unsure(key)} value={spec[key]} decimals={3} onChange={(v) => set(key, v || null)} />
  );

  return (
    <>
      <h2>Check the specs</h2>
      <div className="group">
        <h3>Part</h3>
        <div className="grid part-row">
          {text("part_name", "Part name")}
          {text("part_number", "Part number")}
          {text("revision", "Revision")}
          <NumberField label="Quantity" unsure={unsure("quantity")} value={spec.quantity} min={1} onChange={(v) => set("quantity", v)} />
        </div>
      </div>

      <div className="group">
        <h3>Material, size and finish</h3>
        <div className="grid two">
          <Field label="Material" unsure={unsure("material_key") || unsure("material")}>
            {(id) => (
              <>
                <select id={id} value={known ? spec.material_key! : ""} onChange={(e) => set("material_key", e.target.value || null)}>
                  <option value="">Choose a material</option>
                  {materials.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
                </select>
                {spec.material && (
                  <div className="hint">Drawing says {spec.material}{!known && ". Pick the closest match."}</div>
                )}
              </>
            )}
          </Field>
          <Field label="Units" unsure={unsure("units")}>
            {(id) => (
              <select id={id} value={spec.units} onChange={(e) => set("units", e.target.value as Spec["units"])}>
                <option value="in">Inches</option>
                <option value="mm">Millimeters</option>
              </select>
            )}
          </Field>
        </div>
        <p className="notice">Check these sizes against your drawing. The AI can misread them, for example by leaving out a piece that sticks out.</p>
        <div className="grid four">
          {size("stock_x", "Length")}
          {size("stock_y", "Width")}
          {size("stock_z", "Height")}
          <NumberField label={`Tightest tolerance (± ${spec.units})`} unsure={unsure("tightest_tolerance")} value={spec.tightest_tolerance} decimals={4} onChange={(v) => set("tightest_tolerance", v || null)} />
        </div>
        <div className="grid two">
          {text("finish_treatment", "Finish")}
          {text("surface_finish", "Surface roughness")}
        </div>
      </div>

      <div className={featuresUnsure ? "group flagged" : "group"}>
        <h3>{featuresUnsure ? "Count these against the drawing. The AI wasn\u2019t sure." : "Features"}</h3>
        <div className="grid five">
          {keys.map((k) => (
            <NumberField key={k} label={FEATURES[k]} value={spec.features[k]} onChange={(v) => set("features", { ...spec.features, [k]: v ?? 0 })} />
          ))}
        </div>
        <Field label="Other features, separated by commas">
          {(id) => (
            <input id={id} defaultValue={spec.features.other.join(", ")} onChange={(e) => set("features", { ...spec.features, other: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} />
          )}
        </Field>
      </div>

      {(spec.tolerances.length > 0 || spec.notes.length > 0) && (
        <div className="group from-drawing">
          {spec.tolerances.length > 0 && (
            <div>
              <h3>Tolerances on the drawing</h3>
              <ul>{spec.tolerances.map((t, i) => <li key={i}>{t.feature}: +{t.plus} / −{t.minus} {spec.units}</li>)}</ul>
            </div>
          )}
          {spec.notes.length > 0 && (
            <div>
              <h3>Notes on the drawing</h3>
              <ul>{spec.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
            </div>
          )}
        </div>
      )}
    </>
  );
}
