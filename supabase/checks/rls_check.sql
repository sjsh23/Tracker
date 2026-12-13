-- rls_check.sql
-- LOCAL TESTING ONLY. Run on a fresh database after local_auth_stub.sql,
-- the migration and seed.sql (see supabase/README.md). Any failure raises an
-- error that starts with FAIL; success ends with a PASS notice.

\set ON_ERROR_STOP on


-- 1. As the table owner (like the backend with the service-role key), give the
--    owner at least one row in every table that the seed leaves empty.
reset role;

do $$
declare
  owner uuid := '00000000-0000-0000-0000-000000000000';
  acc uuid; cat uuid; par uuid; msg uuid; tx uuid; run uuid;
begin
  select id into acc from public.accounts   where user_id = owner and name = 'BCA';
  select id into cat from public.categories where user_id = owner and name = 'Food & drinks';

  insert into public.parsers (user_id, sender_match, name)
  values (owner, 'bca@example.com', 'bca_email')
  returning id into par;

  insert into public.raw_messages (user_id, parser_id, source, sender, body, received_at, parse_status)
  values (owner, par, 'email', 'bca@example.com', 'Fake test receipt', now(), 'parsed')
  returning id into msg;

  insert into public.transactions
    (user_id, raw_message_id, account_id, category_id, amount_idr, direction, merchant, occurred_at, source)
  values (owner, msg, acc, cat, 45000, 'debit', 'Kopi Test', now(), 'regex')
  returning id into tx;

  insert into public.merchant_rules (user_id, category_id, pattern, created_from)
  values (owner, cat, 'kopi', 'manual');

  insert into public.llm_requests (user_id, raw_message_id, provider, model, masked_text, mask_check)
  values (owner, msg, 'groq', 'test-model', '[AMOUNT_1] at [MERCHANT_1]', 'passed');

  insert into public.model_runs (user_id, model_name, version, trained_at, train_rows)
  values (owner, 'test_model', '0.1', now(), 10)
  returning id into run;

  insert into public.insights (user_id, model_run_id, transaction_id, type, reason_text)
  values (owner, run, tx, 'anomaly', 'Test insight');
end;
$$;


-- 2. As the second user: sees nothing of the owner's, cannot touch it.
set role authenticated;
select set_config('request.jwt.claims',
  '{"sub": "11111111-1111-1111-1111-111111111111", "role": "authenticated"}', false);

do $$
declare
  owner uuid := '00000000-0000-0000-0000-000000000000';
  me    uuid := '11111111-1111-1111-1111-111111111111';
  t text; n bigint; new_owner uuid;
begin
  foreach t in array array[
    'parsers', 'accounts', 'categories', 'budgets', 'raw_messages',
    'transactions', 'merchant_rules', 'llm_requests', 'model_runs', 'insights'
  ]
  loop
    execute format('select count(*) from public.%I', t) into n;
    if n <> 0 then
      raise exception 'FAIL: second user sees % row(s) in %', n, t;
    end if;
  end loop;

  -- Cannot insert a row claiming to be the owner.
  begin
    insert into public.accounts (user_id, name, type) values (owner, 'Sneaky', 'cash');
    raise exception 'FAIL: second user inserted a row with the owner''s user_id';
  exception when insufficient_privilege then
    null;  -- expected: blocked by the insert policy
  end;

  -- Updates and deletes of the owner's rows match nothing.
  update public.transactions set note = 'changed by second user';
  get diagnostics n = row_count;
  if n <> 0 then raise exception 'FAIL: second user updated % owner row(s)', n; end if;

  delete from public.accounts;
  get diagnostics n = row_count;
  if n <> 0 then raise exception 'FAIL: second user deleted % owner row(s)', n; end if;

  -- Their own insert works, and user_id defaults to them.
  insert into public.accounts (name, type) values ('Test wallet', 'ewallet')
  returning user_id into new_owner;
  if new_owner is distinct from me then
    raise exception 'FAIL: user_id default gave %, expected %', new_owner, me;
  end if;

  raise notice 'ok: second user isolated from owner rows';
end;
$$;


-- 3. Anonymous (not logged in): sees nothing.
set role anon;
select set_config('request.jwt.claims', '', false);

do $$
declare n bigint;
begin
  select count(*) into n from public.transactions;
  if n <> 0 then raise exception 'FAIL: anon sees % transaction(s)', n; end if;
  select count(*) into n from public.accounts;
  if n <> 0 then raise exception 'FAIL: anon sees % account(s)', n; end if;
  raise notice 'ok: anon sees nothing';
end;
$$;


-- 4. As the owner: sees their own rows, and only those.
set role authenticated;
select set_config('request.jwt.claims',
  '{"sub": "00000000-0000-0000-0000-000000000000", "role": "authenticated"}', false);

do $$
declare t text; n bigint;
begin
  foreach t in array array[
    'parsers', 'accounts', 'categories', 'budgets', 'raw_messages',
    'transactions', 'merchant_rules', 'llm_requests', 'model_runs', 'insights'
  ]
  loop
    execute format('select count(*) from public.%I', t) into n;
    if n = 0 then raise exception 'FAIL: owner sees no rows in %', t; end if;
  end loop;

  select count(*) into n from public.accounts;
  if n <> 4 then raise exception 'FAIL: owner sees % accounts, expected 4', n; end if;
  select count(*) into n from public.categories;
  if n <> 7 then raise exception 'FAIL: owner sees % categories, expected 7', n; end if;
  select count(*) into n from public.budgets;
  if n <> 5 then raise exception 'FAIL: owner sees % budgets, expected 5', n; end if;

  raise notice 'ok: owner sees own rows only';
end;
$$;


-- 5. Constraints, delete rules and the updated_at trigger.
reset role;
select set_config('request.jwt.claims', '', false);

do $$
declare
  owner uuid := '00000000-0000-0000-0000-000000000000';
  acc uuid; cat uuid; ts timestamptz;
begin
  select id into acc from public.accounts   where user_id = owner and name = 'BCA';
  select id into cat from public.categories where user_id = owner and name = 'Groceries';

  begin
    insert into public.transactions (user_id, account_id, amount_idr, direction, occurred_at, source)
    values (owner, acc, 0, 'debit', now(), 'manual');
    raise exception 'FAIL: amount_idr = 0 was accepted';
  exception when check_violation then null;
  end;

  begin
    insert into public.transactions (user_id, account_id, amount_idr, direction, occurred_at, source)
    values (owner, acc, 1000, 'up', now(), 'manual');
    raise exception 'FAIL: direction ''up'' was accepted';
  exception when check_violation then null;
  end;

  begin
    insert into public.budgets (user_id, category_id, month, amount_idr)
    values (owner, cat, date '2026-12-02', 500000);
    raise exception 'FAIL: budget month on day 2 was accepted';
  exception when check_violation then null;
  end;

  -- accounts -> transactions is on delete restrict.
  begin
    delete from public.accounts where id = acc;
    raise exception 'FAIL: deleted an account that has transactions';
  exception when foreign_key_violation then null;
  end;

  -- The trigger overwrites updated_at on every update.
  update public.transactions
  set note = 'trigger test', updated_at = timestamptz '2000-01-01'
  where user_id = owner
  returning updated_at into ts;
  if ts = timestamptz '2000-01-01' then
    raise exception 'FAIL: updated_at trigger did not fire';
  end if;

  raise notice 'ok: constraints, delete rule and updated_at trigger';
end;
$$;

-- 6. Migration 0002: discarded status, transfer links and fees.
do $$
declare
  owner uuid := '00000000-0000-0000-0000-000000000000';
  bca uuid; gopay uuid; fees uuid; msg uuid;
  debit_id uuid; credit_id uuid; fee_id uuid; peer uuid; n bigint;
begin
  select id into bca   from public.accounts   where user_id = owner and name = 'BCA';
  select id into gopay from public.accounts   where user_id = owner and name = 'GoPay';
  select id into fees  from public.categories where user_id = owner and name = 'Fees';

  select id into msg from public.raw_messages where user_id = owner limit 1;
  update public.raw_messages set parse_status = 'discarded' where id = msg;

  -- BCA sends 202.500, GoPay receives 200.000: a 2.500 fee.
  insert into public.transactions (user_id, account_id, amount_idr, direction, occurred_at, source, is_transfer)
  values (owner, bca, 202500, 'debit', now(), 'manual', true) returning id into debit_id;
  insert into public.transactions (user_id, account_id, amount_idr, direction, occurred_at, source, is_transfer, transfer_peer_id)
  values (owner, gopay, 200000, 'credit', now(), 'manual', true, debit_id) returning id into credit_id;
  update public.transactions set transfer_peer_id = credit_id where id = debit_id;
  insert into public.transactions (user_id, account_id, category_id, amount_idr, direction, merchant, occurred_at, source, transfer_fee_for_id)
  values (owner, bca, fees, 2500, 'debit', 'Transfer fee', now(), 'manual', debit_id) returning id into fee_id;

  delete from public.transactions where id = credit_id;
  select transfer_peer_id into peer from public.transactions where id = debit_id;
  if peer is not null then
    raise exception 'FAIL: deleting one transfer side did not clear the peer link';
  end if;

  delete from public.transactions where id = debit_id;
  select count(*) into n from public.transactions where id = fee_id;
  if n <> 0 then raise exception 'FAIL: deleting the debit side kept its fee row'; end if;

  raise notice 'ok: discarded status, transfer links and fee cascade';
end;
$$;


-- 7. Migration 0002: claim functions for parsing and retries.
do $$
declare
  owner uuid := '00000000-0000-0000-0000-000000000000';
  m1 uuid; m2 uuid; m3 uuid; n bigint; st text;
begin
  insert into public.raw_messages (user_id, source, sender, body, received_at)
  values (owner, 'email', 'bca@example.com', 'Claim test 1', now()) returning id into m1;

  -- First claim wins, an immediate second claim gets nothing.
  select count(*) into n from public.claim_raw_message(m1);
  if n <> 1 then raise exception 'FAIL: first claim returned % rows', n; end if;
  select count(*) into n from public.claim_raw_message(m1);
  if n <> 0 then raise exception 'FAIL: second claim returned % rows', n; end if;

  -- After 10 minutes the claim is stale and can be taken again.
  update public.raw_messages set last_attempt_at = now() - interval '11 minutes' where id = m1;
  select count(*) into n from public.claim_raw_message(m1);
  if n <> 1 then raise exception 'FAIL: stale claim was not reclaimable'; end if;

  -- With 3 attempts used, no more claims; the sweeper marks it failed.
  update public.raw_messages
  set parse_attempts = 3, last_attempt_at = now() - interval '11 minutes'
  where id = m1;
  select count(*) into n from public.claim_raw_message(m1);
  if n <> 0 then raise exception 'FAIL: claimed a message with 3 attempts'; end if;

  -- A message pending for 11 minutes with no attempt, and a brand new one.
  insert into public.raw_messages (user_id, source, sender, body, received_at, created_at)
  values (owner, 'sms', 'BCA', 'Claim test 2', now(), now() - interval '11 minutes')
  returning id into m2;
  insert into public.raw_messages (user_id, source, sender, body, received_at)
  values (owner, 'sms', 'BCA', 'Claim test 3', now()) returning id into m3;

  select count(*) into n from public.claim_stale_raw_messages(20) where id = m2;
  if n <> 1 then raise exception 'FAIL: sweeper did not claim the stale message'; end if;
  select count(*) into n from public.raw_messages where id = m3 and parse_attempts = 0;
  if n <> 1 then raise exception 'FAIL: sweeper claimed a brand new message'; end if;
  select parse_status into st from public.raw_messages where id = m1;
  if st <> 'failed' then raise exception 'FAIL: 3-attempt message is %, expected failed', st; end if;

  raise notice 'ok: claim functions';
end;
$$;

-- Logged-in users (and anon) cannot call the claim functions.
set role authenticated;
select set_config('request.jwt.claims',
  '{"sub": "00000000-0000-0000-0000-000000000000", "role": "authenticated"}', false);
do $$
begin
  begin
    perform public.claim_stale_raw_messages(1);
    raise exception 'FAIL: authenticated could run claim_stale_raw_messages';
  exception when insufficient_privilege then null;
  end;
  begin
    perform public.claim_raw_message(gen_random_uuid());
    raise exception 'FAIL: authenticated could run claim_raw_message';
  exception when insufficient_privilege then null;
  end;
  raise notice 'ok: claim functions are backend only';
end;
$$;
reset role;

do $$ begin raise notice 'PASS: all schema and RLS checks passed'; end; $$;
