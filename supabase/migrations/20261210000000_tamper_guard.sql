-- 기록 변조 막기 (서버 기준). 설계: docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md 의 "변경: 기록 변조 막기"
--
-- 20261207000000_macro_guard.sql 의 속도·하루 상한에 더해, 다음이면 순위 요약에 '의심' 표시(stats.flagged)를 남깁니다.
-- 저장은 막지 않습니다(오류 없음). 표시된 사람은 전체 순위·기간 순위에서 빠집니다(지금과 같음).
--
-- 1. 처음 올린 기록이 너무 큼: 비교할 지난 기록이 없어 지금까지는 그대로 받았음. 1000000 넘으면 표시.
--    (진짜 오래 친 사람이면 관리 창의 '의심 풀기'로 풀어 줌)
-- 2. 레벨이 총 입력으로 갈 수 없는 높이: 레벨 경험치는 1번에 최대 exp_cap_mult(레벨 부스터 최대 배수, 처음 5)만큼 오르므로
--    레벨 <= level_of(총 입력 * exp_cap_mult). 레벨 표는 private.level_table() (앱 core/balance/levels.py 의 LEVELS 와 같아야 함,
--    tests/test_server_rules.py 가 확인). 나중에 경험치 배율이 생기면 관리자 함수가 exp_cap_mult 를 (지금까지 가장 큰 배율 * 5) 로 올림.
-- 3. 농장에 'dev' 표시: 앱이 디버그 메뉴로 숫자를 바꾼 농장('debug')이나 저장 파일이 앱 밖에서 바뀐 농장('edited')에 남김.
--
-- stats.flag_reason: 처음 표시된 까닭 ('speed', 'day', 'first', 'level', 'debug', 'edited'). 예전 표시는 비어 있음.
-- 본인은 자기 줄의 flag_reason 을 읽을 수 있음 (앱이 안내 글을 고름). 기준 숫자는 화면에 쓰지 않습니다.

alter table public.stats add column flag_reason text
  constraint stats_flag_reason_check check (flag_reason is null or char_length(flag_reason) <= 16);
grant select (flag_reason) on public.stats to authenticated;

insert into public.app_config (key, value) values ('exp_cap_mult', '5') on conflict (key) do nothing;

-- ---------------------------------------------------------------------------
-- 레벨 표 (앱의 LEVELS 와 같음: LEVELS[n-1] = 레벨 n 에 필요한 경험치)
-- ---------------------------------------------------------------------------
create function private.level_table()
returns bigint[]
language sql immutable set search_path = ''
as $$
  select array[
    0, 10, 50, 77, 100, 123, 777, 1000, 1234, 5000,
    7777, 10000, 12345, 20000, 50000, 77777, 100000, 123456, 500000, 777777,
    950914, 1000000, 1234567, 1500000, 1540000, 1590000, 1630000, 1680000, 1730000, 1777777,
    1840000, 1900000, 1970000, 2040000, 2110000, 2180000, 2260000, 2340000, 2420000, 2500000,
    2570000, 2650000, 2730000, 2800000, 2890000, 2970000, 3060000, 3150000, 3240000, 3333333,
    3470000, 3610000, 3760000, 3920000, 4080000, 4250000, 4430000, 4610000, 4800000, 5000000,
    5230000, 5460000, 5710000, 5970000, 6240000, 6520000, 6810000, 7120000, 7440000, 7777777,
    7980000, 8180000, 8390000, 8600000, 8820000, 9040000, 9270000, 9510000, 9750000, 10000000,
    10400000, 10800000, 11300000, 11800000, 12200000, 12800000, 13300000, 13800000, 14400000, 15000000,
    15400000, 15900000, 16400000, 16800000, 17300000, 17800000, 18300000, 18900000, 19400000, 20000000
  ]::bigint[]
$$;

-- 경험치 exp 로 갈 수 있는 레벨 (앱의 level_of 와 같음)
create function private.level_of(exp numeric)
returns int
language sql immutable set search_path = ''
as $$
  select greatest(coalesce(max(i), 1), 1)::int
    from unnest(private.level_table()) with ordinality as t(need, i)
   where exp >= t.need
$$;

-- 총 입력 total 로 갈 수 있는 가장 높은 레벨
create function private.level_cap(total bigint)
returns int
language plpgsql stable set search_path = ''
as $$
declare
  mult numeric;
begin
  select case when c.value ~ '^[0-9]+(\.[0-9]+)?$' then c.value::numeric end into mult
    from public.app_config c where c.key = 'exp_cap_mult';
  return private.level_of(greatest(coalesce(total, 0), 0) * greatest(coalesce(mult, 5), 1));
end
$$;

revoke all on function private.level_table(), private.level_of(numeric), private.level_cap(bigint)
  from public, anon, authenticated;

-- ---------------------------------------------------------------------------
-- 순위 요약 트리거 바꾸기 (20261207000000_macro_guard.sql 의 것을 대신함)
-- ---------------------------------------------------------------------------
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
      allowed := greatest(extract(epoch from (now() - prev.updated_at)), 0) * 60 + 1000 + shared;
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
                                 updated_at, day_start, day_base, day_allow)
  values (new.user_id,
          (select p.nickname from public.profiles p where p.user_id = new.user_id),
          new.level, new.total, cardinality(ids), ids,
          left(case when jsonb_typeof(new.farm -> 'skin') = 'string' then new.farm ->> 'skin' end, 32),
          is_flag, case when is_flag then reason end, now(), d_start, d_base, d_allow)
  on conflict (user_id) do update
    set nickname = excluded.nickname, level = excluded.level, total = excluded.total,
        animal_count = excluded.animal_count, animals = excluded.animals, skin = excluded.skin,
        flagged = excluded.flagged, flag_reason = excluded.flag_reason, updated_at = excluded.updated_at,
        day_start = excluded.day_start, day_base = excluded.day_base, day_allow = excluded.day_allow;
  return null;
end
$$;
