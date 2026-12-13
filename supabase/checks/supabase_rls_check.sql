-- supabase_rls_check.sql
-- Run in the Supabase SQL editor, after the migrations and the seed.
-- Proves that a second user sees none of the owner's rows. Read-only.
--
-- Before running:
--   1. Authentication > Users > Add user: create a test user
--      (for example test2@example.com; you can delete it afterwards).
--   2. Paste that user's User UID on the second_user line below.
--      Use the TEST user, not your own.
--
-- Pass: the editor says "Success. No rows returned".
-- Fail: an error starting with FAIL says what went wrong.

do $$
declare
  second_user uuid := '00000000-0000-0000-0000-000000000000';  -- <-- test user's id
  t text;
  n bigint;
begin
  -- Sanity checks as the database owner, so a pass means something.
  if not exists (select 1 from auth.users where id = second_user) then
    raise exception 'FAIL: % is not a user in auth.users. Paste the test user''s id.', second_user;
  end if;
  if exists (select 1 from public.categories where user_id = second_user) then
    raise exception 'FAIL: % owns seeded rows. Use the test user, not your own id.', second_user;
  end if;
  select count(*) into n from public.categories;
  if n = 0 then
    raise exception 'FAIL: no categories at all. Run seed.sql first.';
  end if;

  -- Act as the second user, the way a logged-in request does.
  perform set_config('request.jwt.claims',
    json_build_object('sub', second_user, 'role', 'authenticated')::text, true);
  execute 'set local role authenticated';

  foreach t in array array[
    'parsers', 'accounts', 'categories', 'budgets', 'raw_messages',
    'transactions', 'merchant_rules', 'llm_requests', 'model_runs', 'insights'
  ]
  loop
    execute format('select count(*) from public.%I', t) into n;
    if n <> 0 then
      raise exception 'FAIL: the second user sees % row(s) in %', n, t;
    end if;
  end loop;

  -- Logged-in users cannot run the backend-only claim functions.
  begin
    perform public.claim_stale_raw_messages(1);
    raise exception 'FAIL: a logged-in user could run claim_stale_raw_messages';
  exception when insufficient_privilege then
    null;
  end;

  execute 'reset role';
end;
$$;
