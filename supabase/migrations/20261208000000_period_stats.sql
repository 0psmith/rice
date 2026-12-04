-- 일·주·월 순위를 위한 하루 칸 (아직 앱 화면은 없음, 서버만 미리 준비).
-- 설계: docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md 의 "변경: 일·주·월 순위 준비와 시즌"
--
-- - stats_daily: 사람마다 한국 시각 하루에 늘어난 총 입력(saves.total)을 모읍니다. 주·월·시즌은 이 칸을 날짜 범위로 더해 셉니다
--   (그래서 주 순위·월 순위·시즌 순위를 위해 따로 초기화할 필요가 없음).
-- - 기록이 올라와 total 이 늘었을 때만 늘어난 만큼 그날에 더합니다. 처음 올린 기록(insert)과 total 이 줄어든 저장(초기화·
--   예전 기록 불러오기)은 더하지 않습니다. 같이 치는 기기의 횟수도 주 기기 total 에 들어오므로 같이 셉니다.
-- - 며칠 꺼 뒀다가 한 번에 올린 기록은 올린 날에 들어갑니다 (알고 있는 빈틈, 문서 참고).
-- - 계정 합치기(admin_merge_accounts)는 total 을 옮기는 것이라 더하지 않고, 합칠 계정의 하루 칸을 남길 계정으로 옮겨 더합니다.
-- - 읽기는 RPC 로만: period_leaderboard (전체·친구 순위), my_periods (내 오늘·이번 주·이번 달).
--   전체 순위는 지금 leaderboard 와 같이 '전체 순위 공개'를 켠 사람만, 매크로 의심(stats.flagged) 표시가 있으면 뺍니다.

-- ---------------------------------------------------------------------------
-- 표
-- ---------------------------------------------------------------------------
create table public.stats_daily (
  user_id  uuid not null references auth.users (id) on delete cascade,
  day      date not null,                    -- 한국 시각 날짜
  presses  bigint not null default 0,        -- 그날 늘어난 총 입력
  primary key (user_id, day),
  constraint stats_daily_presses check (presses >= 0)
);
create index stats_daily_day on public.stats_daily (day, user_id);

alter table public.stats_daily enable row level security;
revoke all on public.stats_daily from anon, authenticated;
grant select, insert, update, delete on public.stats_daily to service_role;
-- 정책 없음: 사용자는 직접 읽거나 쓰지 못하고, 아래 RPC 로만 봅니다.

-- ---------------------------------------------------------------------------
-- 도우미 (private)
-- ---------------------------------------------------------------------------

-- 지금 한국 시각 날짜
create function private.kst_today()
returns date
language sql stable set search_path = ''
as $$
  select (now() at time zone 'Asia/Seoul')::date
$$;

-- 기간 [시작, 끝) : period 'day' / 'week'(월요일 시작) / 'month', back = 0 이면 이번, 1 이면 지난번 ...
create function private.period_range(period text, back int)
returns table (d_from date, d_to date)
language plpgsql stable set search_path = ''
as $$
declare
  today date := private.kst_today();
  b     int := coalesce(back, 0);
  s     date;
begin
  if b < 0 or b > 366 then
    raise exception 'period_invalid' using errcode = 'P0001';
  end if;
  if period = 'day' then
    s := today - b;
    return query select s, s + 1;
  elsif period = 'week' then
    s := date_trunc('week', today::timestamp)::date - 7 * b;
    return query select s, s + 7;
  elsif period = 'month' then
    s := (date_trunc('month', today::timestamp) - make_interval(months => b))::date;
    return query select s, (s + interval '1 month')::date;
  else
    raise exception 'period_invalid' using errcode = 'P0001';
  end if;
end
$$;

-- ---------------------------------------------------------------------------
-- 트리거: 기록이 올라와 total 이 늘면 그날 칸에 더함
-- ---------------------------------------------------------------------------
create function private.saves_to_daily()
returns trigger
language plpgsql security definer set search_path = ''
as $$
begin
  if coalesce(current_setting('ssalmeok.skip_daily', true), '') = 'on' then   -- 계정 합치기 중
    return null;
  end if;
  insert into public.stats_daily as d (user_id, day, presses)
  values (new.user_id, private.kst_today(), new.total - old.total)
  on conflict (user_id, day) do update set presses = d.presses + excluded.presses;
  return null;
end
$$;

create trigger saves_to_daily
  after update of total on public.saves
  for each row when (new.total > old.total)
  execute function private.saves_to_daily();

-- ---------------------------------------------------------------------------
-- 계정 합치기 바꾸기 (20261207000000_macro_guard.sql 의 것을 대신함)
-- ---------------------------------------------------------------------------
-- 옮긴 기록 때문에 total 이 뛴 것은 하루 칸에 더하지 않고(skip_daily), 합칠 계정이 그동안 친 하루 칸은 남길 계정으로 옮겨 더합니다
-- (어느 쪽 기록을 남기든 같은 사람이 친 것이므로). 나머지는 그대로입니다.
create or replace function public.admin_merge_accounts(p_primary uuid, p_secondary uuid, keep_save text)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  res jsonb;
begin
  perform set_config('ssalmeok.skip_daily', 'on', true);
  res := private.merge_accounts(p_primary, p_secondary, keep_save);
  perform set_config('ssalmeok.skip_daily', 'off', true);
  if res ->> 'kept_save' = 'secondary' then
    update public.stats s
       set day_start = (now() at time zone 'Asia/Seoul')::date, day_base = s.total, day_allow = 500000
     where s.user_id = p_primary;
  end if;
  insert into public.stats_daily as d (user_id, day, presses)
  select p_primary, x.day, x.presses from public.stats_daily x where x.user_id = p_secondary
  on conflict (user_id, day) do update set presses = d.presses + excluded.presses;
  delete from public.stats_daily x where x.user_id = p_secondary;
  return res;
end
$$;

-- ---------------------------------------------------------------------------
-- RPC
-- ---------------------------------------------------------------------------

-- 기간 순위. scope 'global' (전체 순위 공개를 켠 사람, 매크로 의심 제외) / 'friends' (나와 수락된 친구).
-- period 'day' / 'week' / 'month', back 0 = 이번, 1 = 지난번. 그 기간에 친 수(presses) 순, 0 인 사람은 빠짐.
create function public.period_leaderboard(scope text, period text, back int default 0, lim int default 50)
returns table (rank bigint, user_id uuid, nickname text, presses bigint, level int, animal_count int, skin text,
               d_from date, d_to date)
language plpgsql stable security definer set search_path = ''
as $$
#variable_conflict use_column
declare
  me uuid := auth.uid();
  n  int := least(greatest(coalesce(lim, 50), 1), 100);
  f  date;
  t  date;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if scope is null or scope not in ('global', 'friends') then
    raise exception 'scope_invalid' using errcode = 'P0001';
  end if;
  select r.d_from, r.d_to into f, t from private.period_range(period, back) r;
  return query
    with sums as (
      select d.user_id, sum(d.presses)::bigint as presses
        from public.stats_daily d
       where d.day >= f and d.day < t
       group by d.user_id
      having sum(d.presses) > 0
    )
    select rank() over (order by x.presses desc), x.user_id, p.nickname, x.presses, s.level, s.animal_count, s.skin,
           f, t
      from sums x
      join public.profiles p on p.user_id = x.user_id
      left join public.stats s on s.user_id = x.user_id
     where (scope = 'global' and p.public_rank and not coalesce(s.flagged, false))
        or (scope = 'friends' and (x.user_id = me or private.are_friends(me, x.user_id)))
     order by x.presses desc, lower(p.nickname)
     limit n;
end
$$;

-- 내 오늘·이번 주·이번 달 친 수 (순위 화면 위에 "오늘 n번" 같은 글을 보일 때)
create function public.my_periods()
returns table (period text, presses bigint, d_from date, d_to date)
language plpgsql stable security definer set search_path = ''
as $$
#variable_conflict use_column
declare
  me uuid := auth.uid();
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  return query
    select k.period, coalesce((select sum(d.presses) from public.stats_daily d
                                where d.user_id = me and d.day >= r.d_from and d.day < r.d_to), 0)::bigint,
           r.d_from, r.d_to
      from unnest(array['day', 'week', 'month']) with ordinality as k(period, ord)
      cross join lateral private.period_range(k.period, 0) r
     order by k.ord;
end
$$;

-- ---------------------------------------------------------------------------
-- 함수 실행 권한
-- ---------------------------------------------------------------------------
revoke all on function public.period_leaderboard(text, text, int, int), public.my_periods()
  from public, anon, authenticated;
grant execute on function public.period_leaderboard(text, text, int, int), public.my_periods() to authenticated;
revoke all on function private.kst_today(), private.period_range(text, int), private.saves_to_daily()
  from public, anon, authenticated;
revoke all on function public.admin_merge_accounts(uuid, uuid, text) from public, anon, authenticated;
grant execute on function public.admin_merge_accounts(uuid, uuid, text) to service_role;
