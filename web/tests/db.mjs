// A real Postgres (PGlite) with just enough of Supabase around it to load our migration.
import { readFileSync } from "node:fs";
import { PGlite } from "@electric-sql/pglite";

const migration = new URL("../../supabase/migrations/0001_shops.sql", import.meta.url);

export async function openDb() {
  const db = new PGlite();
  // Supabase's own defaults hand anon and authenticated everything, so the migration has to take it back.
  await db.exec(`
    create role anon; create role authenticated;
    create schema auth; grant usage on schema auth, public to anon, authenticated;
    create table auth.users (id uuid primary key default gen_random_uuid(), email text);
    create function auth.uid() returns uuid language sql stable as
      $$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
    alter default privileges in schema public grant all on tables to anon, authenticated;
    alter default privileges in schema public grant all on functions to anon, authenticated;`);
  await db.exec(readFileSync(migration, "utf8"));
  return db;
}

/** Run one query the way Supabase does: as the logged-in user, or as anon without one. */
export const as = (db, user, sql, params = []) =>
  db.transaction(async (tx) => {
    await tx.query("select set_config('request.jwt.claim.sub', $1, true)", [user ?? ""]);
    await tx.exec(`set local role ${user ? "authenticated" : "anon"}`);
    return tx.query(sql, params);
  });

export const addUser = async (db, email) =>
  (await db.query("insert into auth.users (email) values ($1) returning id", [email])).rows[0].id;
