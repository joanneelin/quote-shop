import assert from "node:assert/strict";
import { test } from "node:test";
import type { PastQuote, Spec } from "./api.ts";
import { similarQuotes } from "./similar.ts";

const MATERIALS = [{ key: "al_6061", label: "Aluminum 6061" }, { key: "ss_304", label: "Stainless 304" }];
const spec = (change: Partial<Spec> = {}) =>
  ({ part_number: "BR-100", units: "in", material_key: "al_6061", stock_x: 4, stock_y: 2, stock_z: 1, quantity: 25, ...change }) as Spec;
const past = (number: string, size: number[], change: { part?: string; key?: string; label?: string; lines?: object[] } = {}) => ({
  number, date: "2026-12-01", customer: "", part: "Part", quantity: 25, total: 250,
  quote: {
    spec: { part_number: change.part ?? null },
    breakdown: {
      material_key: change.key ?? "al_6061", material_label: change.label ?? "Aluminum 6061",
      part_x_in: size[0], part_y_in: size[1], part_z_in: size[2],
      lines: change.lines ?? [{ quantity: 1, unit_price: 150, minimum_applied: true }, { quantity: 25, unit_price: 10.004, minimum_applied: false }],
    },
  },
}) as PastQuote;
const numbers = (s: Spec, quotes: PastQuote[]) => similarQuotes(s, MATERIALS, quotes).map((q) => q.past.number);

test("needs the same material and every side within 25%", () => {
  const quotes = [past("close", [4.5, 2.2, 1]), past("long", [5.2, 2, 1]), past("thin", [4, 2, 0.5]), past("steel", [4, 2, 1], { key: "ss_304", label: "Stainless 304" })];
  assert.deepEqual(numbers(spec(), quotes), ["close"]);
});

test("ignores which way round the part was drawn, and the units", () => {
  const turned = [past("turned", [1, 4, 2])];
  assert.deepEqual(numbers(spec(), turned), ["turned"]);
  assert.deepEqual(numbers(spec({ units: "mm", stock_x: 101.6, stock_y: 50.8, stock_z: 25.4 }), turned), ["turned"]);
});

test("the same part number always counts and comes first", () => {
  const quotes = [past("exact", [4, 2, 1]), past("same part", [9, 9, 9], { part: "br 100", key: "ss_304", label: "Stainless 304" })];
  assert.deepEqual(numbers(spec(), quotes), ["same part", "exact"]);
  assert.deepEqual(numbers(spec({ part_number: null }), [past("no number", [9, 9, 9])]), []);
});

test("closest first, newest first for ties, three at most", () => {
  const quotes = [past("newer", [4.4, 2, 1]), past("older", [4.4, 2, 1]), past("closest", [4, 2, 1]), past("far", [4.9, 2.4, 1.2])];
  assert.deepEqual(numbers(spec(), quotes), ["closest", "newer", "older"]);
});

test("shows the price for the quantity being quoted when there is one", () => {
  const lines = [{ quantity: 7, unit_price: 21.428571, minimum_applied: true }, { quantity: 25, unit_price: 10.004, minimum_applied: false }];
  const at = (quantity: number | null) => similarQuotes(spec({ quantity }), MATERIALS, [past("q", [4, 2, 1], { lines })])[0];
  assert.deepEqual([at(7).quantity, at(7).unit], [7, 21.43]);
  assert.deepEqual([at(25).quantity, at(25).unit], [25, 10]);
  assert.deepEqual([at(60).quantity, at(60).unit], [25, 10]);
});

test("a shop's own material matches by name, and unreadable quotes are skipped", () => {
  const broken = [{ number: "x", quote: null }, { number: "y", quote: {} }, { number: "z", quote: { breakdown: {} } }] as PastQuote[];
  assert.deepEqual(numbers(spec(), [...broken, past("renamed", [4, 2, 1], { key: "other", label: "ALUMINUM 6061" })]), ["renamed"]);
  assert.deepEqual(numbers(spec({ stock_x: null }), [past("q", [4, 2, 1])]), []);
});
