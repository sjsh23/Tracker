-- seed.sql
-- Starter categories, this month's budgets and four accounts for the owner.
--
-- Before running: replace the owner_id value below with your Supabase Auth
-- user id (Supabase dashboard > Authentication > Users > your user > User UID).
-- That one line is the only thing to edit. It is the same id as OWNER_USER_ID
-- in .env.
--
-- Safe to run more than once: rows that already exist are skipped.
-- Runs as written in the Supabase SQL editor, psql and the Supabase CLI.

do $$
declare
  owner_id   uuid := '00000000-0000-0000-0000-000000000000';  -- <-- your user id
  this_month date := date_trunc('month', now() at time zone 'Asia/Jakarta')::date;
begin
  if not exists (select 1 from auth.users where id = owner_id) then
    raise exception
      'seed.sql: owner_id % is not a user in auth.users. Set it to your id from Authentication > Users.',
      owner_id;
  end if;

  -- user_id is set explicitly: the SQL editor has no logged-in user, so the
  -- auth.uid() default would be null.

  insert into public.categories (user_id, name)
  values
    (owner_id, 'Food & drinks'),
    (owner_id, 'Groceries'),
    (owner_id, 'Transport'),
    (owner_id, 'Shopping'),
    (owner_id, 'Bills'),
    (owner_id, 'Others'),
    (owner_id, 'Fees')   -- transfer fees (see docs/api.md, transfers)
  on conflict (user_id, name) do nothing;

  -- Sample budgets from the design. Groceries has no budget yet.
  insert into public.budgets (user_id, category_id, month, amount_idr)
  select owner_id, c.id, this_month, b.amount_idr
  from (
    values
      ('Food & drinks', 1800000),
      ('Shopping',      1000000),
      ('Bills',         1200000),
      ('Transport',     1000000),
      ('Others',        1000000)
  ) as b (category_name, amount_idr)
  join public.categories c
    on c.user_id = owner_id and c.name = b.category_name
  on conflict (user_id, category_id, month) do nothing;

  insert into public.accounts (user_id, name, type)
  values
    (owner_id, 'Cash',  'cash'),
    (owner_id, 'BCA',   'bank'),
    (owner_id, 'GoPay', 'ewallet'),
    (owner_id, 'OVO',   'ewallet')
  on conflict (user_id, name) do nothing;
end;
$$;
