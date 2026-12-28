-- Accounts, shops, invites and quotes. Every rule here is enforced by the database,
-- so a bug in the app can't show one shop another shop's data.
begin;

create schema private;
revoke all on schema private from public;
grant usage on schema private to authenticated;

create table public.shops (
  id uuid primary key default gen_random_uuid(),
  settings jsonb not null check (jsonb_typeof(settings) = 'object' and pg_column_size(settings) < 300000),
  created_at timestamptz not null default now()
);

-- user_id is the primary key: one shop per account.
create table public.shop_members (
  user_id uuid primary key references auth.users (id) on delete cascade,
  shop_id uuid not null references public.shops (id) on delete cascade,
  role text not null default 'member' check (role in ('owner', 'member')),
  email text not null,
  created_at timestamptz not null default now()
);
create index on public.shop_members (shop_id);

-- Only a hash of the invite code is stored, so reading this table doesn't reveal usable links.
create table public.shop_invites (
  token_hash bytea primary key,
  shop_id uuid not null references public.shops (id) on delete cascade,
  expires_at timestamptz not null default now() + interval '7 days',
  used_at timestamptz
);
create index on public.shop_invites (shop_id);

create function private.my_shop() returns uuid
language sql stable security definer set search_path = '' as
$$ select shop_id from public.shop_members where user_id = (select auth.uid()) $$;

create function private.i_am_owner() returns boolean
language sql stable security definer set search_path = '' as
$$ select exists (select 1 from public.shop_members where user_id = (select auth.uid()) and role = 'owner') $$;

create table public.quotes (
  id uuid primary key default gen_random_uuid(),
  shop_id uuid not null default private.my_shop() references public.shops (id) on delete cascade,
  number text not null check (number ~ '^Q-[0-9]{8}-[0-9]{3,}$'),
  data jsonb not null check (jsonb_typeof(data) = 'object' and pg_column_size(data) < 300000),
  created_by uuid default auth.uid() references auth.users (id) on delete set null,
  created_at timestamptz not null default now(),
  unique (shop_id, number)
);
create index on public.quotes (shop_id, created_at desc);
create index on public.quotes (created_by);

alter table public.shops enable row level security;
alter table public.shop_members enable row level security;
alter table public.shop_invites enable row level security;
alter table public.quotes enable row level security;

revoke all on public.shops, public.shop_members, public.shop_invites, public.quotes from anon, authenticated;
grant select on public.shops, public.shop_members, public.quotes to authenticated;
grant update (settings) on public.shops to authenticated;
grant delete on public.shop_members to authenticated;
grant insert (number, data) on public.quotes to authenticated;  -- shop and author fill themselves in

create policy "see my shop" on public.shops for select to authenticated
  using (id = (select private.my_shop()));
create policy "change my shop's settings" on public.shops for update to authenticated
  using (id = (select private.my_shop())) with check (id = (select private.my_shop()));

create policy "see my coworkers" on public.shop_members for select to authenticated
  using (shop_id = (select private.my_shop()));
create policy "owners remove coworkers" on public.shop_members for delete to authenticated
  using (shop_id = (select private.my_shop()) and (select private.i_am_owner()) and user_id <> (select auth.uid()));

create policy "see my shop's quotes" on public.quotes for select to authenticated
  using (shop_id = (select private.my_shop()));
create policy "add quotes to my shop" on public.quotes for insert to authenticated
  with check (shop_id = (select private.my_shop()) and created_by = (select auth.uid()));

-- Actions that need more than the rules above allow.
create function private.join_shop(shop uuid, new_role text) returns void
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.shop_members (user_id, shop_id, role, email)
    select id, shop, new_role, coalesce(email, '') from auth.users where id = auth.uid();
  if not found then raise exception 'Log in first.'; end if;
exception when unique_violation then
  raise exception 'This account already belongs to a shop.';
end $$;

create function public.create_shop(shop_name text) returns uuid
language plpgsql security definer set search_path = '' as $$
declare new_id uuid;
begin
  if length(trim(coalesce(shop_name, ''))) not between 1 and 100 then
    raise exception 'Enter a shop name of up to 100 characters.';
  end if;
  insert into public.shops (settings)
    values (jsonb_build_object('shop_name', trim(shop_name), 'customized', jsonb_build_array('shop_name')))
    returning id into new_id;
  perform private.join_shop(new_id, 'owner');
  return new_id;
end $$;

create function public.create_invite() returns text
language plpgsql security definer set search_path = '' as $$
declare token text := replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '');
begin
  if not private.i_am_owner() then raise exception 'Only the shop owner can invite people.'; end if;
  delete from public.shop_invites where shop_id = private.my_shop() and (expires_at < now() or used_at is not null);
  insert into public.shop_invites (token_hash, shop_id) values (sha256(convert_to(token, 'UTF8')), private.my_shop());
  return token;
end $$;

create function public.accept_invite(token text) returns void
language plpgsql security definer set search_path = '' as $$
declare shop uuid;
begin
  update public.shop_invites set used_at = now()
    where token_hash = sha256(convert_to(token, 'UTF8')) and used_at is null and expires_at > now()
    returning shop_id into shop;
  if shop is null then raise exception 'This invite link has expired or was already used. Ask for a new one.'; end if;
  perform private.join_shop(shop, 'member');  -- on failure the invite stays unused
end $$;

revoke execute on all functions in schema private from public, anon, authenticated;
grant execute on function private.my_shop(), private.i_am_owner() to authenticated;
revoke execute on function public.create_shop(text), public.create_invite(), public.accept_invite(text) from public, anon;
grant execute on function public.create_shop(text), public.create_invite(), public.accept_invite(text) to authenticated;

commit;
