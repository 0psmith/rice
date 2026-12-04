-- 평생 타이핑·클릭 기록 (통계·명예의 전당 준비, 주인 결정 2026-12-04). 아직 앱 화면·순위 RPC 는 없음, 서버만 미리 모읍니다.
-- 설계: docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md 의 "변경: 평생 타이핑·클릭 기록"
--
-- 앱은 농장에 'counts' {"keys": 평생 센 키 입력, "clicks": 평생 센 클릭} 를 둡니다 (src/ssalmeok/core/farm.py).
-- 시즌 초기화에도 남고, 기록 초기화에서만 0이 됩니다. 앱은 늘 keys >= total 로 맞춥니다.
--
-- - 서버의 평생 칸은 내려가지 않습니다 (명예의 전당 숫자, 주인 쪽 결정 2026-12-04):
--   stats.keys_all   = greatest(farm.counts.keys, total, 지난 keys_all)
--   stats.clicks_all = greatest(farm.counts.clicks, 지난 clicks_all)
--   예전 앱이 counts 를 빼고 올리거나, 기록 초기화·예전 기록 불러오기로 농장의 counts 가 줄어도 서버 값은 그대로입니다
--   (농장 쪽 counts 는 그대로 줄 수 있음). counts 가 없거나 이상하면 0 으로 봅니다.
--   '이상한 값' = 숫자가 아님, 소수, 음수, 10^12 보다 큼 (앱의 COUNT_MAX 와 같음).
-- - stats_daily.clicks: 기록이 올라와 counts.clicks 가 늘었을 때만 늘어난 만큼 그날에 더합니다 (presses 와 같은 규칙:
--   처음 올린 기록(insert)과 줄어든 저장은 더하지 않음. 지난번이나 이번에 counts.clicks 가 없으면 기준이 없으므로 더하지 않음).
--   평생 횟수라 시즌이 바뀌어도 늘어난 만큼만 셉니다.
-- - 클릭은 기록만 합니다: 매크로 의심 표시(flagged)를 켜지 않습니다.
-- - 새 시즌 시작(admin_start_season)은 stats.total 만 0으로 하고 keys_all·clicks_all 은 그대로 둡니다 (고칠 것 없음).
-- - 계정 합치기는 하루 칸의 clicks 도 presses 처럼 옮겨 더합니다. keys_all·clicks_all 은 남길 계정의 줄에 남고,
--   합칠 계정의 기록을 남기면 그 농장 값과 남길 계정의 지난 값 중 큰 값이 됩니다 (합칠 계정의 줄은 지워짐).
-- - 사용자에게는 아직 보이지 않습니다: stats 는 열 단위로만 읽기 허용이라 새 칸은 읽을 수 없고, friend_farm 에서도 뺍니다.
-- 예전 앱은 그대로 씁니다: 바뀐 것은 서버 안의 계산과, 앱이 읽지 않는 칸뿐입니다.

-- ---------------------------------------------------------------------------
-- 표
-- ---------------------------------------------------------------------------
alter table public.stats
  add column keys_all   bigint,       -- 평생 센 키 입력 (farm.counts.keys 와 total 중 큰 값)
  add column clicks_all bigint;       -- 평생 센 클릭 (farm.counts.clicks)

alter table public.stats_daily
  add column clicks bigint not null default 0,      -- 그날 늘어난 평생 클릭
  add constraint stats_daily_clicks check (clicks >= 0);

-- ---------------------------------------------------------------------------
-- 도우미: 농장 counts 의 한 칸 (0 이상 10^12 이하의 정수, 아니면 null)
-- ---------------------------------------------------------------------------
create function private.farm_count(p_farm jsonb, p_key text)
returns bigint
language plpgsql immutable set search_path = ''
as $$
declare
  v numeric;
begin
  if jsonb_typeof(p_farm) is distinct from 'object' or jsonb_typeof(p_farm -> 'counts') is distinct from 'object'
     or jsonb_typeof(p_farm -> 'counts' -> p_key) is distinct from 'number' then
    return null;
  end if;
  v := (p_farm -> 'counts' ->> p_key)::numeric;
  if v < 0 or v > 1000000000000 or v <> trunc(v) then
    return null;
  end if;
  return v::bigint;
end
$$;

-- 지금 있는 순위 요약 채우기 (지금 서버 기록 기준. 예전 앱 기록에는 counts 가 없어 keys_all = total, clicks_all = 0)
update public.stats st
   set keys_all = greatest(coalesce(private.farm_count(sv.farm, 'keys'), 0), sv.total),
       clicks_all = coalesce(private.farm_count(sv.farm, 'clicks'), 0)
  from public.saves sv
 where sv.user_id = st.user_id;

-- ---------------------------------------------------------------------------
-- 순위 요약 트리거 바꾸기 (20261213000000_press_rate.sql 의 것을 대신함)
-- ---------------------------------------------------------------------------
-- 바뀐 것: keys_all·clicks_all 을 채움 (declare 의 n_keys·n_clicks, insert 의 마지막 두 칸, 내려가지 않음). 나머지는 그대로입니다.
create or replace function private.saves_to_stats()
returns trigger
language plpgsql security definer set search_path = ''
as $$
declare
  prev      public.stats;
  ids       text[];
  allowed   numeric;
  is_flag   boolean := false;
  reason    text;
  shared    numeric := 0;
  old_abs   jsonb := '{}'::jsonb;
  new_abs   jsonb := '{}'::jsonb;
  today     date := (now() at time zone 'Asia/Seoul')::date;
  d_start   date;
  d_base    bigint;
  d_allow   bigint;
  dev       text;
  n_keys    bigint := private.farm_count(new.farm, 'keys');
  n_clicks  bigint := private.farm_count(new.farm, 'clicks');
begin
  if tg_op = 'UPDATE' and new.farm is not distinct from old.farm and new.total is not distinct from old.total
     and new.level is not distinct from old.level then
    return null;
  end if;

  if tg_op = 'UPDATE' and jsonb_typeof(old.absorbed) = 'object' then
    old_abs := old.absorbed;
  end if;
  if jsonb_typeof(new.absorbed) = 'object' then
    new_abs := new.absorbed;
  end if;
  select coalesce(sum(greatest(least(private.absorbed_presses(n.value), b.presses::numeric)
                               - private.absorbed_presses(old_abs -> n.key), 0)), 0)
    into shared
    from jsonb_each(new_abs) n
    join public.press_inbox b on b.user_id = new.user_id and b.device_id = n.key;

  select coalesce(array_agg(e.key order by e.key), '{}')
    into ids
    from jsonb_each(case when jsonb_typeof(new.farm -> 'animals') = 'object'
                         then new.farm -> 'animals' else '{}'::jsonb end) e
   where e.key ~ '^[a-z0-9_]{1,32}$'
     and jsonb_typeof(e.value) = 'number'
     and (e.value #>> '{}')::numeric >= 1;

  select * into prev from public.stats s where s.user_id = new.user_id;
  if found then
    is_flag := prev.flagged;
    reason := prev.flag_reason;
    -- 속도
    if prev.updated_at is not null and prev.total is not null then
      allowed := greatest(extract(epoch from (now() - prev.updated_at)), 0) * 90 + 1000 + shared;
      if new.total - prev.total > allowed and not is_flag then
        is_flag := true;
        reason := 'speed';
      end if;
    end if;
    -- 하루 상한
    if prev.day_start is distinct from today or prev.day_base is null or prev.day_allow is null then
      d_start := today;
      d_base := coalesce(prev.total, new.total);
      d_allow := 500000 * (1 + coalesce(floor(greatest(extract(epoch from (now() - prev.updated_at)), 0) / 86400), 0));
    else
      d_start := prev.day_start;
      d_base := prev.day_base;
      d_allow := prev.day_allow;
    end if;
    if new.total - d_base > d_allow and not is_flag then
      is_flag := true;
      reason := 'day';
    end if;
  else
    -- 처음 올린 기록: 지난 기록이 없으니 크기만 봄
    d_start := today;
    d_base := new.total;
    d_allow := 500000;
    if new.total > 1000000 then
      is_flag := true;
      reason := 'first';
    end if;
  end if;

  -- 레벨이 총 입력으로 갈 수 없는 높이
  if not is_flag and new.level > private.level_cap(new.total) then
    is_flag := true;
    reason := 'level';
  end if;

  -- 앱이 남긴 디버그·파일 변경 표시
  dev := case when jsonb_typeof(new.farm -> 'dev') = 'string' then new.farm ->> 'dev' end;
  if not is_flag and dev in ('debug', 'edited') then
    is_flag := true;
    reason := dev;
  end if;

  insert into public.stats as s (user_id, nickname, level, total, animal_count, animals, skin, flagged, flag_reason,
                                 updated_at, day_start, day_base, day_allow, keys_all, clicks_all)
  values (new.user_id,
          (select p.nickname from public.profiles p where p.user_id = new.user_id),
          new.level, new.total, cardinality(ids), ids,
          left(case when jsonb_typeof(new.farm -> 'skin') = 'string' then new.farm ->> 'skin' end, 32),
          is_flag, case when is_flag then reason end, now(), d_start, d_base, d_allow,
          -- 평생 횟수: 내려가지 않음 (농장 값·total·지난 값 중 큰 값). 클릭은 의심 표시와 무관
          greatest(coalesce(n_keys, 0), new.total, coalesce(prev.keys_all, 0)),
          greatest(coalesce(n_clicks, 0), coalesce(prev.clicks_all, 0)))
  on conflict (user_id) do update
    set nickname = excluded.nickname, level = excluded.level, total = excluded.total,
        animal_count = excluded.animal_count, animals = excluded.animals, skin = excluded.skin,
        flagged = excluded.flagged, flag_reason = excluded.flag_reason, updated_at = excluded.updated_at,
        day_start = excluded.day_start, day_base = excluded.day_base, day_allow = excluded.day_allow,
        keys_all = excluded.keys_all, clicks_all = excluded.clicks_all;
  return null;
end
$$;

-- ---------------------------------------------------------------------------
-- 하루 칸 트리거 바꾸기 (20261211000000_admin.sql 의 것을 대신함)
-- ---------------------------------------------------------------------------
-- 바뀐 것: counts.clicks 가 늘어난 만큼 clicks 칸에도 더함. presses 계산은 그대로입니다.
create or replace function private.saves_to_daily()
returns trigger
language plpgsql security definer set search_path = ''
as $$
declare
  delta    bigint;
  c_new    bigint;
  c_old    bigint;
  d_clicks bigint := 0;
begin
  if coalesce(current_setting('ssalmeok.skip_daily', true), '') = 'on' then   -- 계정 합치기 중
    return null;
  end if;
  delta := greatest(case when new.season > old.season then new.total else new.total - old.total end, 0);
  c_new := private.farm_count(new.farm, 'clicks');
  c_old := private.farm_count(old.farm, 'clicks');
  if c_new is not null and c_old is not null and c_new > c_old then
    d_clicks := c_new - c_old;
  end if;
  if delta = 0 and d_clicks = 0 then
    return null;
  end if;
  insert into public.stats_daily as d (user_id, day, presses, clicks)
  values (new.user_id, private.kst_today(), delta, d_clicks)
  on conflict (user_id, day) do update set presses = d.presses + excluded.presses, clicks = d.clicks + excluded.clicks;
  return null;
end
$$;

drop trigger saves_to_daily on public.saves;
create trigger saves_to_daily
  after update of total, season, farm on public.saves
  for each row when (new.total > old.total or new.season > old.season
                     or (new.farm -> 'counts') is distinct from (old.farm -> 'counts'))
  execute function private.saves_to_daily();

-- ---------------------------------------------------------------------------
-- 계정 합치기 바꾸기 (20261208000000_period_stats.sql 의 것을 대신함)
-- ---------------------------------------------------------------------------
-- 바뀐 것: 합칠 계정의 하루 칸을 옮겨 더할 때 clicks 도 같이. 나머지는 그대로입니다.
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
  insert into public.stats_daily as d (user_id, day, presses, clicks)
  select p_primary, x.day, x.presses, x.clicks from public.stats_daily x where x.user_id = p_secondary
  on conflict (user_id, day) do update set presses = d.presses + excluded.presses, clicks = d.clicks + excluded.clicks;
  delete from public.stats_daily x where x.user_id = p_secondary;
  return res;
end
$$;

-- ---------------------------------------------------------------------------
-- friend_farm 바꾸기 (20261207000000_macro_guard.sql 의 것을 대신함): 평생 횟수 칸은 아직 돌려주지 않음
-- ---------------------------------------------------------------------------
create or replace function public.friend_farm(other uuid)
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
declare
  me uuid := auth.uid();
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if other is distinct from me and not private.are_friends(me, other) then
    raise exception 'not_friend' using errcode = 'P0001';
  end if;
  return (select to_jsonb(s) - 'day_start' - 'day_base' - 'day_allow' - 'keys_all' - 'clicks_all'
            from public.stats s where s.user_id = other);
end
$$;

-- ---------------------------------------------------------------------------
-- 실행 권한 (create or replace 는 예전 권한을 그대로 둠: 새로 만든 도우미만)
-- ---------------------------------------------------------------------------
revoke all on function private.farm_count(jsonb, text) from public, anon, authenticated;
