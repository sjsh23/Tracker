-- local_auth_stub.sql
-- LOCAL TESTING ONLY. Never run this on the Supabase project.
--
-- A plain Postgres has none of the things Supabase provides. This file adds a
-- minimal stand-in so the migration and seed run unchanged:
--   * schema auth with an auth.users table (just the id column)
--   * auth.uid(), which reads the `sub` claim of the request JWT, like Supabase
--   * the roles anon, authenticated and service_role
--   * default grants on public, like Supabase's
--   * two test users: the owner (the placeholder id in seed.sql) and a second user

create schema if not exists auth;

create table if not exists auth.users (
  id uuid primary key
);

-- Supabase's auth.uid(): PostgREST puts the JWT claims in request.jwt.claims.
create or replace function auth.uid()
returns uuid
language sql
stable
as $$
  select coalesce(
    nullif(current_setting('request.jwt.claim.sub', true), ''),
    nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub'
  )::uuid
$$;

do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'anon') then
    create role anon nologin noinherit;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'authenticated') then
    create role authenticated nologin noinherit;
  end if;
  if not exists (select 1 from pg_roles where rolname = 'service_role') then
    create role service_role nologin noinherit bypassrls;
  end if;
end;
$$;

grant usage on schema public, auth to anon, authenticated, service_role;
grant execute on function auth.uid() to anon, authenticated, service_role;

-- Supabase grants table privileges broadly and relies on row-level security.
alter default privileges in schema public
  grant all on tables to anon, authenticated, service_role;
alter default privileges in schema public
  grant all on functions to anon, authenticated, service_role;
alter default privileges in schema public
  grant all on sequences to anon, authenticated, service_role;

-- Stand-in for two people signing up.
insert into auth.users (id)
values
  ('00000000-0000-0000-0000-000000000000'),  -- owner (seed.sql placeholder)
  ('11111111-1111-1111-1111-111111111111')   -- second test user
on conflict (id) do nothing;
