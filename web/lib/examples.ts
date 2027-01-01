import type { PastQuote } from "./api";

/**
 * Made-up past quotes, shown only with the sample bracket and only until someone has quotes of
 * their own. Prices come from the pricing engine with the starting shop settings.
 */
const example = (part: string, size: number[], quantity: number, units: Record<number, number>): PastQuote => ({
  number: `Example: ${part}`, date: "", customer: "", part, quantity, total: units[quantity] * quantity,
  quote: {
    spec: { part_number: null },
    breakdown: {
      material_key: "al_6061", material_label: "Aluminum 6061", part_x_in: size[0], part_y_in: size[1], part_z_in: size[2],
      lines: Object.entries(units).map(([q, unit_price]) => ({ quantity: Number(q), unit_price, minimum_applied: false })),
    },
  },
});

export const EXAMPLES = [
  example("Motor mount", [4.25, 2.25, 0.75], 25, { 1: 151.74, 10: 74.79, 25: 69.66, 100: 67.09 }),
  example("Sensor plate", [4.5, 2, 0.625], 10, { 1: 150, 10: 50.85, 25: 45.72, 100: 43.15 }),
  example("Clamp block", [3.5, 2, 0.875], 25, { 1: 150, 10: 48.04, 25: 42.91, 100: 40.35 }),
];
