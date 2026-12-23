-- Run once in the Supabase SQL Editor. No password or API key belongs here.
begin;
create table if not exists public.myenglish_progress (
  user_id uuid primary key references auth.users(id) on delete cascade,
  revision uuid not null,
  snapshot jsonb not null check (jsonb_typeof(snapshot) = 'object'),
  updated_at timestamptz not null default now()
);
alter table public.myenglish_progress enable row level security;
revoke all on public.myenglish_progress from anon, public, authenticated;
grant select, insert, update on public.myenglish_progress to authenticated;
drop policy if exists "Own English progress" on public.myenglish_progress;
create policy "Own English progress" on public.myenglish_progress
  for all to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);
commit;
