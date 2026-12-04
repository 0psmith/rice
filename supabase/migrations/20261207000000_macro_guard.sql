-- 매크로 막기 (서버 기준). 설계: docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md 의 "변경: 매크로 막기 (서버 기준)"
--
-- 키 입력은 앱이 세므로, 서버는 늘어난 총 입력(stats.total)이 사람이 칠 수 있는 만큼인지만 봅니다.
-- 넘으면 순위 요약에 '매크로 의심' 표시(stats.flagged)만 남깁니다. 저장·보내기는 막지 않고(오류 없음),
-- 표시된 사람은 전체 순위에서만 빠집니다(친구 순위에는 나옴, 20261204000000_init.sql 의 leaderboard).
-- 한 번 켜진 표시는 그대로 남습니다 (지금은 주인이 끄는 화면이 없음).
--
-- 1. 속도: 지난번 이후 초당 60 + 1000 (+ 같이 친 횟수) 까지. 전에는 초당 50 이었음.
--    앱이 1초에 60번까지 세므로(손바닥으로 문지르는 짧은 몰아치기는 봐줌) 서버도 같은 기준입니다.
--    saves_to_stats(기록 올리기)와 push_presses(같이 치는 기기의 횟수 보내기) 둘 다.
-- 2. 하루 상한: 한국 시각으로 하루에 총 입력이 500000 넘게 늘면 표시.
--    stats.day_start(그날), day_base(그날 처음 본 총 입력), day_allow(그날 늘어도 되는 양).
--    날이 바뀐 뒤 처음 올린 기록은 지난번 올린 뒤 흐른 날 수만큼 한도를 늘려 줍니다
--    (며칠 오프라인으로 치고 한 번에 올린 기록을 벌주지 않으려고): 500000 * (1 + 흐른 날 수).
--    처음 올린 기록은 판단할 기준이 없으므로 표시하지 않습니다.
-- 3. day_* 칸은 숫자 기준이 드러나므로 사용자에게 보이지 않게 합니다 (stats 는 열 단위로만 읽기 허용, friend_farm 에서 뺌).
--    본인 표시는 지금처럼 stats 에서 본인 줄의 flagged 를 읽습니다 (RLS: 본인 줄은 늘 보임). 새 RPC 는 없습니다.
-- 예전 앱(2.4.1, 2.5.x)은 그대로 씁니다: 바뀐 것은 서버 안의 판단과, 앱이 읽지 않는 칸뿐입니다.

-- ---------------------------------------------------------------------------
-- stats: 하루 상한 칸
-- ---------------------------------------------------------------------------
alter table public.stats
  add column day_start date,          -- 하루 상한을 세는 날 (Asia/Seoul)
  add column day_base  bigint,        -- 그날 처음 본 총 입력 (지난번 올린 기록의 total)
  add column day_allow bigint;        -- 그날 늘어도 되는 양

-- 읽기는 열 단위로만: day_* 는 로그인한 사람도 못 읽음 (쓰기는 지금처럼 트리거만, authenticated 에게 쓰기 권한 없음)
revoke select on public.stats from authenticated;
grant select (user_id, nickname, level, total, animal_count, animals, skin, flagged, updated_at)
  on public.stats to authenticated;

-- ---------------------------------------------------------------------------
-- 순위 요약 트리거 바꾸기 (20261206000000_press_inbox.sql 의 것을 대신함)
-- ---------------------------------------------------------------------------
-- 기록이 올라오면 순위 요약을 만듭니다.
-- 동물: farm.animals 의 {id: 마릿수} 중 1마리 이상인 id. 스킨: farm.skin.
-- 매크로 의심 표시 (막지는 않음, 한 번 켜지면 유지):
--   속도: 지난번 이후 늘어난 total 이 (지난 초 * 60 + 1000 + 같이 친 횟수) 보다 크면.
--         같이 친 횟수 = 이번 저장에서 반영 위치(absorbed)가 늘어난 만큼, 기기마다 우편함 누적까지만.
--   하루: 그날 처음 본 total 보다 day_allow 넘게 늘면.
-- 농장·총 입력·레벨이 그대로인 저장(touch_save, 주 기기 이어 받기)은 아무것도 하지 않습니다 (하루 칸도 그대로).
create or replace function private.saves_to_stats()
returns trigger
language plpgsql security definer set search_path = ''
as $$
declare
  prev      public.stats;
  ids       text[];
  allowed   numeric;
  is_flag   boolean := false;
  shared    numeric := 0;
  old_abs   jsonb := '{}'::jsonb;
  new_abs   jsonb := '{}'::jsonb;
  today     date := (now() at time zone 'Asia/Seoul')::date;
  d_start   date;
  d_base    bigint;
  d_allow   bigint;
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
    -- 속도
    if prev.updated_at is not null and prev.total is not null then
      allowed := greatest(extract(epoch from (now() - prev.updated_at)), 0) * 60 + 1000 + shared;
      if new.total - prev.total > allowed then
        is_flag := true;
      end if;
    end if;
    -- 하루 상한: 날이 바뀌었으면 지난번 total 부터 다시 셈 (흐른 날 수만큼 한도를 늘림)
    if prev.day_start is distinct from today or prev.day_base is null or prev.day_allow is null then
      d_start := today;
      d_base := coalesce(prev.total, new.total);
      d_allow := 500000 * (1 + coalesce(floor(greatest(extract(epoch from (now() - prev.updated_at)), 0) / 86400), 0));
    else
      d_start := prev.day_start;
      d_base := prev.day_base;
      d_allow := prev.day_allow;
    end if;
    if new.total - d_base > d_allow then
      is_flag := true;
    end if;
  else
    -- 처음 올린 기록: 판단할 기준이 없음
    d_start := today;
    d_base := new.total;
    d_allow := 500000;
  end if;

  insert into public.stats as s (user_id, nickname, level, total, animal_count, animals, skin, flagged, updated_at,
                                 day_start, day_base, day_allow)
  values (new.user_id,
          (select p.nickname from public.profiles p where p.user_id = new.user_id),
          new.level, new.total, cardinality(ids), ids,
          left(case when jsonb_typeof(new.farm -> 'skin') = 'string' then new.farm ->> 'skin' end, 32),
          is_flag, now(), d_start, d_base, d_allow)
  on conflict (user_id) do update
    set nickname = excluded.nickname, level = excluded.level, total = excluded.total,
        animal_count = excluded.animal_count, animals = excluded.animals, skin = excluded.skin,
        flagged = excluded.flagged, updated_at = excluded.updated_at,
        day_start = excluded.day_start, day_base = excluded.day_base, day_allow = excluded.day_allow;
  return null;
end
$$;

-- ---------------------------------------------------------------------------
-- push_presses 바꾸기 (20261206000000_press_inbox.sql 의 것을 대신함, 속도 기준만 초당 50 -> 60)
-- ---------------------------------------------------------------------------
-- 같이 치는 기기가 밀린 횟수를 보냅니다. 누적에 더하고 {presses, clicks, seq, applied} 를 돌려줍니다.
-- p_seq: 묶음 번호(1부터 늘림). 이미 받은 번호 이하면 더하지 않고 applied=false 와 지금 누적을 돌려줍니다
--        (응답을 못 받아 같은 묶음을 다시 보낸 경우). null 이면 번호 없이 늘 더합니다.
-- 한 번에 키 입력 200000, 클릭 20000 까지. 지난번 보낸 뒤 흐른 시간에 비해 너무 많으면(초당 60 + 1000,
-- 처음 보는 기기는 1시간으로 봄) 순위 요약에 매크로 의심 표시만 남깁니다 (막지는 않음, saves_to_stats 와 같은 기준).
-- 한 사람의 기기 줄은 20개까지: 새 기기가 오면 가장 오래 보내지 않은 줄을 지웁니다.
create or replace function public.push_presses(p_device_id text, p_device_name text, p_presses bigint, p_clicks bigint,
                                               p_seq bigint default null)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  me      uuid := auth.uid();
  cur     public.press_inbox;
  elapsed numeric;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if p_device_id is null or char_length(p_device_id) not between 1 and 100 then
    raise exception 'device_invalid' using errcode = 'P0001';
  end if;
  if p_presses is null or p_clicks is null or p_presses < 0 or p_clicks < 0 or (p_seq is not null and p_seq < 1) then
    raise exception 'presses_invalid' using errcode = 'P0001';
  end if;
  if p_presses > 200000 or p_clicks > 20000 then
    raise exception 'presses_too_many' using errcode = 'P0001';
  end if;

  select * into cur from public.press_inbox b
   where b.user_id = me and b.device_id = p_device_id
   for update;
  if found then
    elapsed := greatest(extract(epoch from (now() - cur.updated_at)), 0);
  else
    delete from public.press_inbox b
     where b.user_id = me
       and b.device_id in (select x.device_id from public.press_inbox x
                            where x.user_id = me
                            order by x.updated_at desc, x.device_id
                            offset 19);
    insert into public.press_inbox (user_id, device_id, device_name)
    values (me, p_device_id, left(p_device_name, 100))
    on conflict (user_id, device_id) do nothing;
    select * into cur from public.press_inbox b
     where b.user_id = me and b.device_id = p_device_id
     for update;
    elapsed := 3600;
  end if;

  if p_seq is not null and p_seq <= cur.seq then
    return jsonb_build_object('presses', cur.presses, 'clicks', cur.clicks, 'seq', cur.seq, 'applied', false);
  end if;

  if p_presses > elapsed * 60 + 1000 then
    update public.stats s set flagged = true where s.user_id = me;
  end if;

  update public.press_inbox b
     set presses = b.presses + p_presses,
         clicks = b.clicks + p_clicks,
         seq = coalesce(p_seq, b.seq),
         device_name = coalesce(left(p_device_name, 100), b.device_name),
         updated_at = now()
   where b.user_id = me and b.device_id = p_device_id
  returning * into cur;
  return jsonb_build_object('presses', cur.presses, 'clicks', cur.clicks, 'seq', cur.seq, 'applied', true);
end
$$;

-- ---------------------------------------------------------------------------
-- friend_farm 바꾸기 (20261204000000_init.sql 의 것을 대신함): 하루 상한 칸은 돌려주지 않음
-- ---------------------------------------------------------------------------
-- 친구(또는 나)의 농장 요약 (stats 한 줄을 JSON 으로). 기록을 올린 적이 없으면 null.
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
  return (select to_jsonb(s) - 'day_start' - 'day_base' - 'day_allow' from public.stats s where s.user_id = other);
end
$$;

-- ---------------------------------------------------------------------------
-- admin_merge_accounts 바꾸기 (20261204000000_init.sql 의 것을 대신함)
-- ---------------------------------------------------------------------------
-- 계정 합치기에서 합칠 계정의 기록을 남기면 total 이 한 번에 크게 바뀝니다. merge_accounts 가 치트 표시는 되돌리지만
-- 하루 칸(day_base)은 예전 계정 기준으로 남아 다음 올리기에서 하루 상한에 걸릴 수 있으므로, 옮긴 기록을 그날의 기준으로 다시 잡습니다.
-- Edge Function 이 PostgREST 로 부를 수 있게 public 에 둔 입구. service_role 만 실행할 수 있습니다 (권한은 그대로 남음).
create or replace function public.admin_merge_accounts(p_primary uuid, p_secondary uuid, keep_save text)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  res jsonb;
begin
  res := private.merge_accounts(p_primary, p_secondary, keep_save);
  if res ->> 'kept_save' = 'secondary' then
    update public.stats s
       set day_start = (now() at time zone 'Asia/Seoul')::date, day_base = s.total, day_allow = 500000
     where s.user_id = p_primary;
  end if;
  return res;
end
$$;

-- ---------------------------------------------------------------------------
-- 함수 실행 권한 (create or replace 는 권한을 그대로 두지만, 이 파일만 읽어도 알 수 있게 다시 적음)
-- ---------------------------------------------------------------------------
revoke all on function public.push_presses(text, text, bigint, bigint, bigint), public.friend_farm(uuid),
  public.admin_merge_accounts(uuid, uuid, text)
  from public, anon, authenticated;
grant execute on function public.push_presses(text, text, bigint, bigint, bigint), public.friend_farm(uuid)
  to authenticated;
grant execute on function public.admin_merge_accounts(uuid, uuid, text) to service_role;
