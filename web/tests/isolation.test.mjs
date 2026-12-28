import assert from "node:assert/strict";
import { before, test } from "node:test";
import { addUser, as, openDb } from "./db.mjs";

let db, ann, abe, bob, eve, annShop, bobShop;
const denied = /permission denied|row-level security/;
const quote = "insert into quotes (number, data) values ($1, $2)";
const count = async (who, table) => (await as(db, who, `select * from ${table}`)).rows.length;

before(async () => {
  db = await openDb();
  [ann, abe, bob, eve] = await Promise.all(["ann@a.test", "abe@a.test", "bob@b.test", "eve@e.test"].map((e) => addUser(db, e)));
  annShop = (await as(db, ann, "select create_shop(' Ann Machine ') id")).rows[0].id;
  bobShop = (await as(db, bob, "select create_shop('Bob Tool') id")).rows[0].id;
  await as(db, ann, quote, ["Q-20260101-001", { secret: "ann" }]);
  await as(db, bob, quote, ["Q-20260101-001", { secret: "bob" }]); // same number, different shop
});

test("each shop sees only its own rows", async () => {
  for (const [who, shop, name] of [[ann, annShop, "ann"], [bob, bobShop, "bob"]]) {
    assert.deepEqual((await as(db, who, "select id from shops")).rows, [{ id: shop }]);
    assert.deepEqual((await as(db, who, "select shop_id, data from quotes")).rows, [{ shop_id: shop, data: { secret: name } }]);
    assert.deepEqual((await as(db, who, "select user_id from shop_members")).rows, [{ user_id: who }]);
  }
});

test("someone without a shop sees nothing and can't add quotes", async () => {
  for (const t of ["shops", "quotes", "shop_members"]) assert.equal(await count(eve, t), 0);
  await assert.rejects(as(db, eve, quote, ["Q-20260101-009", {}]), /null value|row-level security/);
});

test("logged-out visitors can't touch anything", async () => {
  for (const t of ["shops", "quotes", "shop_members", "shop_invites"]) await assert.rejects(count(null, t), denied);
  for (const f of ["create_shop('x')", "create_invite()", "accept_invite('x')"]) {
    await assert.rejects(as(db, null, `select ${f}`), denied);
  }
});

test("a shop can't change another shop", async () => {
  const r = await as(db, bob, "update shops set settings = '{}' where id = $1", [annShop]);
  assert.equal(r.affectedRows, 0);
  await as(db, bob, "update shops set settings = settings || '{\"hourly_rate\": 1}'"); // no filter: only his changes
  const ann1 = (await as(db, ann, "select settings from shops")).rows[0].settings;
  assert.deepEqual(ann1, { shop_name: "Ann Machine", customized: ["shop_name"] });
  await assert.rejects(as(db, bob, "update shops set id = $1", [annShop]), denied);
});

test("quotes can't be planted in another shop, forged, edited or deleted", async () => {
  await assert.rejects(as(db, bob, "insert into quotes (shop_id, number, data) values ($1, 'Q-20260101-002', '{}')", [annShop]), denied);
  await assert.rejects(as(db, bob, "insert into quotes (created_by, number, data) values ($1, 'Q-20260101-002', '{}')", [ann]), denied);
  await assert.rejects(as(db, bob, "update quotes set data = '{}'"), denied);
  await assert.rejects(as(db, bob, "delete from quotes"), denied);
  await assert.rejects(as(db, bob, quote, ["Q-20260101-001", {}]), /duplicate key/);
  await assert.rejects(as(db, bob, quote, ["../settings", {}]), /check constraint/);
});

test("nobody can add themselves to a shop or promote themselves", async () => {
  await assert.rejects(as(db, eve, "insert into shop_members (user_id, shop_id, role, email) values ($1, $2, 'owner', '')", [eve, annShop]), denied);
  await assert.rejects(as(db, bob, "update shop_members set shop_id = $1", [annShop]), denied);
  await assert.rejects(as(db, eve, "select private.join_shop($1, 'owner')", [annShop]), denied);
  await assert.rejects(as(db, ann, "select create_shop('Second')"), /already belongs/);
  assert.equal((await db.query("select * from shops")).rows.length, 2); // the failed one left nothing behind
});

test("invites work once, for one shop, and members can't make them", async () => {
  const token = (await as(db, ann, "select create_invite() t")).rows[0].t;
  assert.equal(token.length, 64);
  await assert.rejects(as(db, ann, "select * from shop_invites"), denied);
  await assert.rejects(as(db, bob, "select accept_invite($1)", [token]), /already belongs/);
  await as(db, abe, "select accept_invite($1)", [token]); // still usable after Bob's failed try
  assert.equal(await count(abe, "quotes"), 1);
  assert.equal(await count(ann, "shop_members"), 2);
  await assert.rejects(as(db, eve, "select accept_invite($1)", [token]), /expired or was already used/);
  await assert.rejects(as(db, abe, "select create_invite()"), /Only the shop owner/);
  await assert.rejects(as(db, eve, "select create_invite()"), /Only the shop owner/);

  const old = (await as(db, ann, "select create_invite() t")).rows[0].t;
  await db.query("update shop_invites set expires_at = now() - interval '1 minute'");
  await assert.rejects(as(db, eve, "select accept_invite($1)", [old]), /expired/);
});

test("only an owner removes people, only from their shop, and access ends at once", async () => {
  const remove = (who, target) => as(db, who, "delete from shop_members where user_id = $1", [target]).then((r) => r.affectedRows);
  assert.equal(await remove(abe, ann), 0);
  assert.equal(await remove(bob, abe), 0);
  assert.equal(await remove(ann, ann), 0); // a shop can't lose its owner this way
  assert.equal(await remove(ann, abe), 1);
  assert.equal(await count(abe, "quotes"), 0);
});
