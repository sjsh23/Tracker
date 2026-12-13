-- 0002_transfers_retries_discard.sql
-- Schema changes needed by the API spec (docs/api.md):
--   1. Transfers: link the two sides, and tie a fee row to the debit side.
--   2. Retries: count parse attempts so stuck `pending` messages can be retried,
--      with claim functions so only one worker parses a message at a time.
--   3. Review: a `discarded` status for messages whose draft was thrown away.


-- ---------------------------------------------------------------------------
-- 1. Transfers
-- ---------------------------------------------------------------------------

-- The other side of an internal transfer (BCA debit <-> GoPay credit).
-- Both rows point at each other. Deleting one side clears the link.
alter table public.transactions
  add column transfer_peer_id uuid
    references public.transactions (id) on delete set null;

-- Set only on a fee row created when a transfer's debit is larger than its
-- credit. Points at the debit side; deleting that row deletes the fee too.
alter table public.transactions
  add column transfer_fee_for_id uuid
    references public.transactions (id) on delete cascade;

create index transactions_transfer_peer_id_idx
  on public.transactions (transfer_peer_id);
create index transactions_transfer_fee_for_id_idx
  on public.transactions (transfer_fee_for_id);


-- ---------------------------------------------------------------------------
-- 2. Retries
-- ---------------------------------------------------------------------------

alter table public.raw_messages
  add column parse_attempts int not null default 0,
  add column last_attempt_at timestamptz;

-- Finds pending messages by "last attempt, or arrival if never attempted".
create index raw_messages_pending_idx
  on public.raw_messages ((coalesce(last_attempt_at, created_at)))
  where parse_status = 'pending';

-- Claim one message for parsing. One atomic UPDATE: if two callers race,
-- Postgres re-checks the WHERE clause after the first one commits, so only one
-- gets the row back. The caller parses only if a row is returned.
-- Used by POST /ingest only; the background LLM task continues the same claim
-- and never claims again. The sweeper uses claim_stale_raw_messages.
create function public.claim_raw_message(p_id uuid)
returns setof public.raw_messages
language sql
security invoker
set search_path = ''
as $$
  update public.raw_messages
  set last_attempt_at = now(),
      parse_attempts  = parse_attempts + 1
  where id = p_id
    and parse_status = 'pending'
    and parse_attempts < 3
    and (last_attempt_at is null or last_attempt_at < now() - interval '10 minutes')
  returning *;
$$;

-- Used by the retry sweeper (on startup and every 5 minutes).
-- First gives up on messages that already had 3 attempts (they become `failed`
-- and show in the review queue), then claims up to p_limit messages that have
-- been pending for more than 10 minutes since their last attempt or arrival.
create function public.claim_stale_raw_messages(p_limit int default 20)
returns setof public.raw_messages
language plpgsql
security invoker
set search_path = ''
as $$
begin
  update public.raw_messages
  set parse_status = 'failed'
  where parse_status = 'pending'
    and parse_attempts >= 3
    and coalesce(last_attempt_at, created_at) < now() - interval '10 minutes';

  return query
  with picked as (
    select id
    from public.raw_messages
    where parse_status = 'pending'
      and parse_attempts < 3
      and coalesce(last_attempt_at, created_at) < now() - interval '10 minutes'
    order by coalesce(last_attempt_at, created_at)
    limit p_limit
    for update skip locked
  )
  update public.raw_messages r
  set last_attempt_at = now(),
      parse_attempts  = r.parse_attempts + 1
  from picked
  where r.id = picked.id
  returning r.*;
end;
$$;

-- Only the backend (its direct postgres connection) may claim messages.
revoke execute on function public.claim_raw_message(uuid) from public, anon, authenticated;
revoke execute on function public.claim_stale_raw_messages(int) from public, anon, authenticated;
grant execute on function public.claim_raw_message(uuid) to service_role;
grant execute on function public.claim_stale_raw_messages(int) to service_role;


-- ---------------------------------------------------------------------------
-- 3. Review: `discarded`
-- ---------------------------------------------------------------------------

alter table public.raw_messages
  drop constraint raw_messages_parse_status_check;

alter table public.raw_messages
  add constraint raw_messages_parse_status_check
    check (parse_status in
      ('pending', 'parsed', 'llm', 'review', 'failed', 'duplicate', 'discarded'));
