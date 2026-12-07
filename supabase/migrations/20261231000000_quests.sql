-- 일일 퀘스트·도전과제 (이슈 #160·#161). 설계: docs/plans/2026-12-08-일일-퀘스트와-도전과제.md (주인 결정 2026-12-08, 저장 위치 C)
--
-- 진행도는 농장(saves.farm)의 'quest' 칸과 농장 값에서 셉니다(앱 core/quest.py 와 같은 계산). 받은 기록과 보석 수는 여기(서버)가 정합니다.
-- 보석은 운영 우편과 같은 순서로 앱이 농장에 넣습니다: quest_claim -> grant 번호 -> 앱이 arcade.claimed 에 (QUEST_KEY_BASE + 번호) 적고 저장
-- -> quest_ack. 앱이 그 사이에 꺼지면 quest_state 의 pending 으로 되살립니다.
--
-- 1. 설정 app_config 'quests' (값 길이 8192자까지). 정리 규칙 private.quest_clean 은 앱 core/quest.py 의 clean_config 와 같고,
--    기본값 private.quest_default 와 범위 함수는 앱 core/balance/quests.py 와 같습니다(tests/test_server_rules.py 가 확인).
-- 2. 표: quest_grants(한 번 [수령]마다 한 줄, 앱 쪽 번호의 근원), quest_daily_claims(일일 받은 기록, 같은 날 같은 퀘스트는 한 줄),
--    quest_ach(도전과제마다 받은 데까지의 진행도 값 upto). 모두 RLS 를 켜고 정책 없이 RPC 로만 씀.
-- 3. 함수
--    quest_config()                         누구나: 지금 설정 (정리한 것)
--    quest_state()                          로그인: {now, day, daily: {id: claimed_at}, ach: {id: upto}, arcade_today, pending: [{id, gems}]}
--    quest_claim(p_daily, p_ach, p_progress) 로그인: 확인을 거쳐 받은 기록을 적고 grant 한 줄. {grant: {id, gems} 또는 null, done, refused: [{id, why}]}
--    quest_ack(p_ids)                       로그인: 내 grant 의 delivered_at 을 채움 (고친 줄 수)
--    admin_set_quests(p_defs)               관리자·주인: 설정 검사 후 저장 (app_config 트리거가 정책 번호를 올림)
-- 4. 플레이 기록 종류에 'quest' (앱이 보내기 전에 서버가 먼저 알아야 묶음이 거절되지 않음)
--
-- 오류: not_logged_in, not_admin, quest_no_save(올라온 기록 없음), quest_day(일일을 받는데 올라온 농장의 quest.day 가 오늘이 아님),
--       quest_invalid(인자 모양), quest_config_invalid(관리 설정). 퀘스트마다의 거절은 refused 의 why: unknown, hidden, claimed, not_done.
--
-- 설계에서 정한 것 (docs 와 같음):
-- - 하루 경계는 한국 시각(private.kst_today()). 일일은 올라온 농장의 quest.day 가 오늘이어야 받음.
-- - 오락실 판 수는 arcade_runs 의 오늘(끝낸 때 한국 날짜) done 이고 seconds >= min_seconds 인 판 (짧은 판·rejected·void 는 안 셈).
-- - 도전과제 단계: have = upto / step, top = 진행도 / step (max 가 있으면 거기까지), 받을 단계 = top - have, 새 upto = greatest(upto, top * step).
--   받은 기록은 단계 번호가 아니라 진행도 값이라 step 을 바꿔도 흔들리지 않음. 시즌 초기화로 진행도가 내려가면 지난 upto 를 넘어야 다음 단계.
-- - 타자(keys) 도전과제만 기능을 켠 때부터 셈(주인 결정 4번): 그 사람의 첫 quest_state/quest_claim 때 upto 를 그때 counts.keys 로 채움.
-- - 레벨 진행도는 least(saves.level, private.level_cap(saves.total)) (변조 막기와 같은 한도), 작물 레벨업은 작물마다 999 까지.
-- - 배경 모음은 서버가 내장 스킨의 배경 여부를 모르므로 앱이 보낸 수(p_progress.<id>)와 가진 스킨 수(기본 스킨 뺌) 중 작은 쪽 (주인 결정 11번).
-- - 관리 설정은 있던 id 를 지우거나 종류를 바꾸지 못함(받은 기록이 id 를 가리킴): 숨김(hidden)을 씀.

-- ---------------------------------------------------------------------------
-- 설정: 범위·기본값·정리
-- ---------------------------------------------------------------------------
-- 일일(주간도 같은 규칙) 종류 -> 목표(target) 범위. 앱 core/balance/quests.py 의 DAILY_TARGETS
create function private.quest_daily_types()
returns table (kind text, lo bigint, hi bigint)
language sql immutable set search_path = ''
as $$
  values ('login'::text, 1::bigint, 1::bigint),
         ('gacha', 1, 100),
         ('keys', 1000, 1000000),
         ('arcade', 1, 20),
         ('harvest', 1, 10000),
         ('sell', 1, 100)
$$;

-- 도전과제 종류 -> 단계 간격(step) 범위. 앱 ACH_STEPS
create function private.quest_ach_types()
returns table (kind text, lo bigint, hi bigint)
language sql immutable set search_path = ''
as $$
  values ('animals'::text, 1::bigint, 100::bigint),
         ('backgrounds', 1, 100),
         ('effects', 1, 100),
         ('crops', 1, 100),
         ('keys', 10000, 10000000),
         ('level', 1, 100),
         ('auto', 1, 100),
         ('basket', 1, 100),
         ('basket_full', 1, 100),
         ('crop_levels', 1, 100)
$$;

-- 기본 설정. 앱 DEFAULT_QUESTS 와 같은 JSON (tests/test_server_rules.py 가 $q$ 사이를 읽어 비교)
create function private.quest_default()
returns jsonb
language sql immutable set search_path = ''
as $$
  select $q${
  "v": 1,
  "daily": [
    {"id": "login", "type": "login", "name": "로그인하기", "target": 1, "gems": 1},
    {"id": "gacha", "type": "gacha", "name": "뽑기 1회 하기", "target": 1, "gems": 5},
    {"id": "keys1", "type": "keys", "name": "타자치기 (1)", "target": 10000, "gems": 10},
    {"id": "keys2", "type": "keys", "name": "타자치기 (2)", "target": 20000, "gems": 10},
    {"id": "keys3", "type": "keys", "name": "타자치기 (3)", "target": 30000, "gems": 10},
    {"id": "arcade", "type": "arcade", "name": "오락실 3회 완료", "target": 3, "gems": 30},
    {"id": "harvest", "type": "harvest", "name": "작물 1번 수확하기", "target": 1, "gems": 5},
    {"id": "sell", "type": "sell", "name": "바구니 판매 1회 하기", "target": 1, "gems": 5}
  ],
  "weekly": [],
  "achievements": [
    {"id": "animals", "type": "animals", "name": "동물 모음", "step": 10, "gems": 5},
    {"id": "backgrounds", "type": "backgrounds", "name": "배경 모음", "step": 5, "gems": 5},
    {"id": "effects", "type": "effects", "name": "효과 모음", "step": 5, "gems": 5},
    {"id": "crops", "type": "crops", "name": "작물 모음", "step": 10, "gems": 10},
    {"id": "keys", "type": "keys", "name": "타자치기", "step": 100000, "gems": 30},
    {"id": "level", "type": "level", "name": "레벨 달성", "step": 10, "gems": 10},
    {"id": "auto", "type": "auto", "name": "자동 수확을 구매함", "step": 1, "gems": 20, "max": 1},
    {"id": "basket", "type": "basket", "name": "바구니 확장", "step": 1, "gems": 10},
    {"id": "basket_full", "type": "basket_full", "name": "바구니를 꽉 채워 봤음", "step": 1, "gems": 30, "max": 1},
    {"id": "crop_levels", "type": "crop_levels", "name": "작물 레벨업", "step": 1, "gems": 2}
  ]
}$q$::jsonb
$$;

-- v 가 lo 이상 hi 이하의 정수(JSON 숫자, 5.0 은 5)면 그 수, 아니면 null (참/거짓·글자는 null). 앱 core/quest.py 의 _int_in
create function private.quest_int(v jsonb, lo bigint, hi bigint)
returns bigint
language plpgsql immutable set search_path = ''
as $$
declare
  n numeric;
begin
  if v is null or jsonb_typeof(v) <> 'number' then
    return null;
  end if;
  n := (v #>> '{}')::numeric;
  if n <> trunc(n) or n < lo or n > hi then
    return null;
  end if;
  return n::bigint;
end
$$;

-- 설정 한 줄을 정리한 것 (이상하면 null). 앱 clean_line 과 같은 규칙: 모든 칸이 있어야 하고(id, type, name, 일일은 target, 도전과제는 step, gems),
-- hidden 은 참/거짓(참일 때만 남김), 도전과제의 max 는 선택(null 이면 없는 것). 모르는 칸은 뺌.
create function private.quest_line(p_section text, l jsonb)
returns jsonb
language plpgsql immutable set search_path = ''
as $$
declare
  ach  boolean := p_section = 'achievements';
  fld  text := case when p_section = 'achievements' then 'step' else 'target' end;
  r_lo bigint;
  r_hi bigint;
  num  bigint;
  gems bigint;
  top  bigint;
  res  jsonb;
begin
  if l is null or jsonb_typeof(l) <> 'object' then
    return null;
  end if;
  if jsonb_typeof(l -> 'id') is distinct from 'string' or (l ->> 'id') !~ '^[a-z][a-z0-9_]{0,31}$' then
    return null;
  end if;
  if jsonb_typeof(l -> 'name') is distinct from 'string' or char_length(l ->> 'name') not between 1 and 20 then
    return null;
  end if;
  if jsonb_typeof(l -> 'type') is distinct from 'string' then
    return null;
  end if;
  if ach then
    select t.lo, t.hi into r_lo, r_hi from private.quest_ach_types() t where t.kind = l ->> 'type';
  else
    select t.lo, t.hi into r_lo, r_hi from private.quest_daily_types() t where t.kind = l ->> 'type';
  end if;
  if r_lo is null then
    return null;
  end if;
  num := private.quest_int(l -> fld, r_lo, r_hi);
  gems := private.quest_int(l -> 'gems', 0, 1000);
  if num is null or gems is null then
    return null;
  end if;
  res := jsonb_build_object('id', l -> 'id', 'type', l -> 'type', 'name', l -> 'name', fld, num, 'gems', gems);
  if ach and l ? 'max' and jsonb_typeof(l -> 'max') <> 'null' then
    top := private.quest_int(l -> 'max', 1, 100000);
    if top is null then
      return null;
    end if;
    res := res || jsonb_build_object('max', top);
  end if;
  if l ? 'hidden' then
    if jsonb_typeof(l -> 'hidden') <> 'boolean' then
      return null;
    end if;
    if (l ->> 'hidden')::boolean then
      res := res || '{"hidden": true}'::jsonb;
    end if;
  end if;
  return res;
end
$$;

-- 정리한 설정 {"v": 1, "daily", "weekly", "achievements"}. 앱 clean_config 와 같음: 객체가 아니면 기본값, 칸이 목록이 아니면 그 칸만 기본값,
-- 이상한 줄은 그 줄만 빼고, 같은 id 는 처음 것만, 도전과제는 종류마다 첫 줄만, 일일·주간은 12줄까지.
create function private.quest_clean(raw jsonb)
returns jsonb
language plpgsql immutable set search_path = ''
as $$
declare
  dflt  jsonb := private.quest_default();
  res   jsonb := '{"v": 1}'::jsonb;
  sec   text;
  lines jsonb;
  kept  jsonb;
  ids   text[];
  kinds text[];
  l     jsonb;
  c     jsonb;
begin
  if raw is null or jsonb_typeof(raw) <> 'object' then
    return dflt;
  end if;
  foreach sec in array array['daily', 'weekly', 'achievements'] loop
    lines := raw -> sec;
    if lines is null or jsonb_typeof(lines) <> 'array' then
      res := res || jsonb_build_object(sec, dflt -> sec);
      continue;
    end if;
    kept := '[]'::jsonb;
    ids := '{}';
    kinds := '{}';
    for l in select t.e from jsonb_array_elements(lines) with ordinality as t(e, i) order by t.i loop
      c := private.quest_line(sec, l);
      if c is null or (c ->> 'id') = any (ids) then
        continue;
      end if;
      if sec = 'achievements' then
        if (c ->> 'type') = any (kinds) then
          continue;
        end if;
        kinds := kinds || (c ->> 'type');
      elsif jsonb_array_length(kept) >= 12 then
        continue;
      end if;
      ids := ids || (c ->> 'id');
      kept := kept || jsonb_build_array(c);
    end loop;
    res := res || jsonb_build_object(sec, kept);
  end loop;
  return res;
end
$$;

-- 지금 설정 (app_config 'quests', 없거나 JSON 이 아니면 기본값)
create function private.quest_cfg()
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
declare
  raw jsonb;
begin
  begin
    select c.value::jsonb into raw from public.app_config c where c.key = 'quests';
  exception when others then
    raw := null;
  end;
  return private.quest_clean(raw);
end
$$;

-- app_config 값 길이: 'arcade' 4096자, 'quests' 8192자, 다른 키는 256자
alter table public.app_config drop constraint app_config_text_length;
alter table public.app_config add constraint app_config_text_length check (
  char_length(key) between 1 and 64
  and char_length(value) <= case key when 'arcade' then 4096 when 'quests' then 8192 else 256 end);

insert into public.app_config (key, value)
  values ('quests', private.quest_default()::text)
  on conflict (key) do nothing;

-- 지금 설정 (누구나, 로그인 안 해도: 로그인하지 않은 사람도 창과 진행도를 봄)
create function public.quest_config()
returns jsonb
language sql stable security definer set search_path = ''
as $$
  select private.quest_cfg()
$$;

-- ---------------------------------------------------------------------------
-- 표
-- ---------------------------------------------------------------------------
-- 한 번 [수령]마다 한 줄. 앱은 (QUEST_KEY_BASE + id) 를 농장 arcade.claimed 에 적고 저장한 뒤 quest_ack 로 delivered_at 을 채움
create table public.quest_grants (
  id           bigint generated always as identity primary key,
  user_id      uuid not null references auth.users (id) on delete cascade,
  gems         bigint not null check (gems >= 0),
  detail       jsonb not null default '{}'::jsonb,    -- {"day", "daily": [id], "ach": {id: [이전 upto, 새 upto]}}
  created_at   timestamptz not null default now(),
  delivered_at timestamptz                            -- null = 앱이 아직 넣었다고 알리지 않음
);
create index quest_grants_pending_idx on public.quest_grants (user_id, id) where delivered_at is null;

-- 일일 받은 기록 (같은 날 같은 퀘스트는 한 줄)
create table public.quest_daily_claims (
  user_id    uuid not null references auth.users (id) on delete cascade,
  quest_id   text not null check (char_length(quest_id) between 1 and 32),
  day        date not null,                           -- 한국 시각 날짜
  gems       bigint not null check (gems >= 0),
  grant_id   bigint references public.quest_grants (id) on delete set null,
  claimed_at timestamptz not null default now(),
  primary key (user_id, quest_id, day)
);

-- 도전과제마다 받은 데까지의 진행도 값 (평생, 시즌과 상관없음)
create table public.quest_ach (
  user_id    uuid not null references auth.users (id) on delete cascade,
  ach_id     text not null check (char_length(ach_id) between 1 and 32),
  upto       bigint not null default 0 check (upto >= 0),
  updated_at timestamptz not null default now(),
  primary key (user_id, ach_id)
);

alter table public.quest_grants enable row level security;
alter table public.quest_daily_claims enable row level security;
alter table public.quest_ach enable row level security;
revoke all on public.quest_grants, public.quest_daily_claims, public.quest_ach from anon, authenticated;
grant select, insert, update, delete on public.quest_grants, public.quest_daily_claims, public.quest_ach to service_role;

-- ---------------------------------------------------------------------------
-- 진행도 (서버 쪽 계산, 앱 core/quest.py 와 같음)
-- ---------------------------------------------------------------------------
-- JSON 숫자면 그 값, 아니면 0
create function private.quest_num(v jsonb)
returns numeric
language sql immutable set search_path = ''
as $$
  select case when jsonb_typeof(v) = 'number' then (v #>> '{}')::numeric else 0 end
$$;

-- 도전과제 종류의 진행도. p_level 은 부르는 쪽이 least(saves.level, level_cap(total)) 로 줌.
-- p_hint: 앱이 보낸 진행도 (배경 모음만 씀: 서버 값과 작은 쪽)
create function private.ach_progress(p_farm jsonb, p_level bigint, p_kind text, p_hint numeric default null)
returns bigint
language plpgsql immutable set search_path = ''
as $$
declare
  f    jsonb := case when jsonb_typeof(p_farm) = 'object' then p_farm else '{}'::jsonb end;
  arr  jsonb;
  seen jsonb := case when jsonb_typeof(p_farm #> '{quest,seen}') = 'array' then p_farm #> '{quest,seen}' else '[]'::jsonb end;
  n    numeric := 0;
begin
  if p_kind = 'animals' then
    arr := case when jsonb_typeof(f -> 'animals') = 'object' then f -> 'animals' else '{}'::jsonb end;
    select count(*) into n from jsonb_each(arr) a where private.quest_num(a.value) >= 1;
  elsif p_kind = 'backgrounds' then
    arr := case when jsonb_typeof(f -> 'skins') = 'array' then f -> 'skins' else '[]'::jsonb end;
    select count(distinct e #>> '{}') into n from jsonb_array_elements(arr) e
     where jsonb_typeof(e) = 'string' and (e #>> '{}') <> 'green';                 -- 기본 스킨(DEFAULT_SKIN) 뺌
    if p_hint is not null then
      n := least(n, greatest(floor(p_hint), 0));
    end if;
  elsif p_kind = 'effects' then
    arr := case when jsonb_typeof(f -> 'effects') = 'array' then f -> 'effects' else '[]'::jsonb end;
    select count(distinct e) into n from jsonb_array_elements(arr) e;
  elsif p_kind = 'crops' then
    arr := case when jsonb_typeof(f -> 'crops') = 'array' then f -> 'crops' else '[]'::jsonb end;
    select count(distinct e -> 'id') into n from jsonb_array_elements(arr) e where jsonb_typeof(e) = 'object';
  elsif p_kind = 'keys' then
    n := private.quest_num(f #> '{counts,keys}');
  elsif p_kind = 'level' then
    n := coalesce(p_level, 1);
  elsif p_kind = 'basket' then
    n := floor((coalesce(nullif(private.quest_num(f #> '{basket,cap}'), 0), 100) - 100) / 100);
  elsif p_kind = 'crop_levels' then
    arr := case when jsonb_typeof(f -> 'crops') = 'array' then f -> 'crops' else '[]'::jsonb end;
    select coalesce(sum(least(greatest(private.quest_num(e -> 'level') - 1, 0), 999)), 0) into n
      from jsonb_array_elements(arr) e where jsonb_typeof(e) = 'object';
  elsif p_kind = 'auto' then
    n := case when seen ? 'auto' or (f -> 'auto') = 'true'::jsonb then 1 else 0 end;
  elsif p_kind = 'basket_full' then
    n := case when seen ? 'basket_full' then 1 else 0 end;
  end if;
  return least(greatest(floor(n), 0), 1000000000000000)::bigint;
end
$$;

-- 일일 퀘스트 종류의 오늘 진행도 (올라온 농장의 quest.day 가 오늘인지는 부르는 쪽이 봄)
create function private.quest_daily_progress(p_kind text, p_farm jsonb, p_arcade int)
returns bigint
language plpgsql immutable set search_path = ''
as $$
begin
  if p_kind = 'login' then
    return 1;
  elsif p_kind = 'arcade' then
    return coalesce(p_arcade, 0);
  elsif p_kind = 'keys' then
    return greatest(private.quest_num(p_farm #> '{counts,keys}') - private.quest_num(p_farm #> '{quest,keys0}'), 0)::bigint;
  elsif p_kind in ('gacha', 'harvest', 'sell') then
    return greatest(private.quest_num(p_farm #> array['quest', 'n', p_kind]), 0)::bigint;
  end if;
  return 0;
end
$$;

-- 오늘(한국 시각) 끝낸 오락실 판 수: done 이고 min_seconds 이상 (짧은 판·rejected·void 는 안 셈). 판은 2시간 안에 끝나야 하므로 시작 때로 범위를 줄임
create function private.quest_arcade_today(p_user uuid)
returns int
language sql stable security definer set search_path = ''
as $$
  select count(*)::int
    from public.arcade_runs r
   where r.user_id = p_user and r.status = 'done'
     and r.started_at >= (private.kst_today()::timestamp at time zone 'Asia/Seoul') - interval '2 hours'
     and r.ended_at >= (private.kst_today()::timestamp at time zone 'Asia/Seoul')
     and r.ended_at < ((private.kst_today() + 1)::timestamp at time zone 'Asia/Seoul')
     and r.seconds >= (private.arcade_cfg() ->> 'min_seconds')::numeric
$$;

-- 기능을 켠 때부터 세는 도전과제(타자 keys): 받은 기록이 없으면 지금 진행도로 채움 (주인 결정 4번, 앱 NO_RETRO)
create function private.quest_seed(p_user uuid, p_farm jsonb)
returns void
language sql security definer set search_path = ''
as $$
  insert into public.quest_ach (user_id, ach_id, upto)
  select p_user, a ->> 'id', private.ach_progress(p_farm, 1, 'keys')
    from jsonb_array_elements(private.quest_cfg() -> 'achievements') a
   where a ->> 'type' = 'keys'
  on conflict (user_id, ach_id) do nothing
$$;

-- ---------------------------------------------------------------------------
-- 상태·받기·알림 (로그인)
-- ---------------------------------------------------------------------------
create function public.quest_state()
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  me    uuid := auth.uid();
  today date := private.kst_today();
  f     jsonb;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  select s.farm into f from public.saves s where s.user_id = me;
  if found then
    perform private.quest_seed(me, f);
  end if;
  return jsonb_build_object(
    'now', now(),
    'day', today,
    'daily', coalesce((select jsonb_object_agg(c.quest_id, c.claimed_at) from public.quest_daily_claims c
                        where c.user_id = me and c.day = today), '{}'::jsonb),
    'ach', coalesce((select jsonb_object_agg(a.ach_id, a.upto) from public.quest_ach a where a.user_id = me), '{}'::jsonb),
    'arcade_today', private.quest_arcade_today(me),
    'pending', coalesce((select jsonb_agg(jsonb_build_object('id', g.id, 'gems', g.gems) order by g.id) from public.quest_grants g
                          where g.user_id = me and g.delivered_at is null), '[]'::jsonb));
end
$$;

-- 받기. p_daily: 일일 id, p_ach: 도전과제 id (같은 id 는 한 번, 합쳐 64개까지), p_progress: {과제 id: 앱이 센 진행도} (배경 모음만 씀).
-- 보석 수는 서버 설정으로 정함(앱이 보낸 값이 아님). 받은 것이 있고 보석이 0보다 크면 grant 한 줄.
create function public.quest_claim(p_daily text[], p_ach text[], p_progress jsonb default null)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  me       uuid := auth.uid();
  today    date := private.kst_today();
  cfg      jsonb;
  f        jsonb;
  lvl      bigint;
  tot      bigint;
  d_ids    text[];
  a_ids    text[];
  qid      text;
  line     jsonb;
  arc      int;
  prog     bigint;
  cur      bigint;
  step     bigint;
  mx       bigint;
  have     bigint;
  top      bigint;
  ready    bigint;
  new_upto bigint;
  hint     numeric;
  gems     bigint;
  total    bigint := 0;
  done     jsonb := '[]'::jsonb;
  refused  jsonb := '[]'::jsonb;
  d_got    text[] := '{}';
  a_got    jsonb := '{}'::jsonb;
  gid      bigint;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if p_progress is not null and jsonb_typeof(p_progress) <> 'object' then
    raise exception 'quest_invalid' using errcode = 'P0001';
  end if;
  -- 같은 id 는 한 번 (처음 나온 차례대로)
  d_ids := array(select x from unnest(coalesce(p_daily, '{}')) with ordinality as t(x, i) where x is not null group by x order by min(i));
  a_ids := array(select x from unnest(coalesce(p_ach, '{}')) with ordinality as t(x, i) where x is not null group by x order by min(i));
  if cardinality(d_ids) + cardinality(a_ids) > 64 then
    raise exception 'quest_invalid' using errcode = 'P0001';
  end if;
  perform pg_advisory_xact_lock(hashtextextended('quest_claim:' || me::text, 0));   -- 같은 사람의 받기는 하나씩
  select s.farm, s.level, s.total into f, lvl, tot from public.saves s where s.user_id = me;
  if not found then
    raise exception 'quest_no_save' using errcode = 'P0001';
  end if;
  if cardinality(d_ids) > 0 and (f #>> '{quest,day}') is distinct from today::text then
    raise exception 'quest_day' using errcode = 'P0001';
  end if;
  perform private.quest_seed(me, f);
  cfg := private.quest_cfg();
  lvl := least(greatest(coalesce(lvl, 1), 1), private.level_cap(coalesce(tot, 0)));

  -- 일일
  foreach qid in array d_ids loop
    select e into line from jsonb_array_elements(cfg -> 'daily') e where e ->> 'id' = qid;
    if line is null then
      refused := refused || jsonb_build_object('id', qid, 'why', 'unknown');
      continue;
    end if;
    if (line ->> 'hidden')::boolean is true then
      refused := refused || jsonb_build_object('id', qid, 'why', 'hidden');
    elsif exists (select 1 from public.quest_daily_claims c where c.user_id = me and c.quest_id = qid and c.day = today) then
      refused := refused || jsonb_build_object('id', qid, 'why', 'claimed');
    else
      if line ->> 'type' = 'arcade' and arc is null then
        arc := private.quest_arcade_today(me);
      end if;
      prog := private.quest_daily_progress(line ->> 'type', f, arc);
      if prog < (line ->> 'target')::bigint then
        refused := refused || jsonb_build_object('id', qid, 'why', 'not_done');
      else
        gems := (line ->> 'gems')::bigint;
        insert into public.quest_daily_claims (user_id, quest_id, day, gems) values (me, qid, today, gems);
        total := total + gems;
        d_got := d_got || qid;
        done := done || to_jsonb(qid);
      end if;
    end if;
    line := null;
  end loop;

  -- 도전과제
  foreach qid in array a_ids loop
    select e into line from jsonb_array_elements(cfg -> 'achievements') e where e ->> 'id' = qid;
    if line is null then
      refused := refused || jsonb_build_object('id', qid, 'why', 'unknown');
      continue;
    end if;
    if (line ->> 'hidden')::boolean is true then
      refused := refused || jsonb_build_object('id', qid, 'why', 'hidden');
      line := null;
      continue;
    end if;
    hint := case when p_progress is not null and jsonb_typeof(p_progress -> qid) = 'number' then (p_progress ->> qid)::numeric end;
    prog := private.ach_progress(f, lvl, line ->> 'type', hint);
    insert into public.quest_ach (user_id, ach_id, upto) values (me, qid, 0) on conflict (user_id, ach_id) do nothing;
    select a.upto into cur from public.quest_ach a where a.user_id = me and a.ach_id = qid for update;
    step := (line ->> 'step')::bigint;
    mx := (line ->> 'max')::bigint;
    have := cur / step;
    top := prog / step;
    if mx is not null then
      have := least(have, mx);
      top := least(top, mx);
    end if;
    ready := greatest(top - have, 0);
    if ready = 0 then
      refused := refused || jsonb_build_object('id', qid, 'why', case when mx is not null and have >= mx then 'claimed' else 'not_done' end);
    else
      new_upto := greatest(cur, top * step);
      update public.quest_ach a set upto = new_upto, updated_at = now()
       where a.user_id = me and a.ach_id = qid and a.upto = cur;
      gems := ready * (line ->> 'gems')::bigint;
      total := total + gems;
      a_got := a_got || jsonb_build_object(qid, jsonb_build_array(cur, new_upto));
      done := done || to_jsonb(qid);
    end if;
    line := null;
  end loop;

  if total > 0 then
    insert into public.quest_grants (user_id, gems, detail)
      values (me, total, jsonb_build_object('day', today, 'daily', to_jsonb(d_got), 'ach', a_got))
      returning id into gid;
    update public.quest_daily_claims c set grant_id = gid
     where c.user_id = me and c.day = today and c.quest_id = any (d_got);
  end if;
  return jsonb_build_object('grant', case when gid is null then null else jsonb_build_object('id', gid, 'gems', total) end,
                            'done', done, 'refused', refused);
end
$$;

-- 앱이 grant 의 보석을 농장에 넣고 저장했음 (내 줄만, 이미 알린 줄은 그대로). 고친 줄 수
create function public.quest_ack(p_ids bigint[])
returns int
language plpgsql security definer set search_path = ''
as $$
declare
  me uuid := auth.uid();
  n  int;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  update public.quest_grants g set delivered_at = now()
   where g.user_id = me and g.id = any (coalesce(p_ids, '{}')) and g.delivered_at is null;
  get diagnostics n = row_count;
  return n;
end
$$;

-- ---------------------------------------------------------------------------
-- 관리: 설정 바꾸기
-- ---------------------------------------------------------------------------
-- p_defs: {"daily", "weekly", "achievements"} 중 바꿀 칸(없는 칸은 지금 그대로, "v" 는 무시). 줄이 하나라도 이상하면 거절(빼고 쓰지 않음):
-- 줄 모양·범위, 같은 칸에 같은 id, 도전과제는 종류마다 한 줄, 일일·주간 12줄까지, 있던 id 를 지우거나 종류를 바꿈(숨김을 씀), 8192자.
create function public.admin_set_quests(p_defs jsonb)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  cur   jsonb;
  res   jsonb;
  sec   text;
  lines jsonb;
  ids   text[];
  kinds text[];
  l     jsonb;
  c     jsonb;
  k     text;
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  if p_defs is null or jsonb_typeof(p_defs) <> 'object' then
    raise exception 'quest_config_invalid' using errcode = 'P0001';
  end if;
  for k in select jsonb_object_keys(p_defs) loop
    if k not in ('v', 'daily', 'weekly', 'achievements') then
      raise exception 'quest_config_invalid' using errcode = 'P0001';
    end if;
  end loop;
  perform 1 from public.app_config c where c.key = 'quests' for update;   -- 두 관리자가 동시에 바꿀 때 하나씩
  cur := private.quest_cfg();
  res := '{"v": 1}'::jsonb;
  foreach sec in array array['daily', 'weekly', 'achievements'] loop
    if not p_defs ? sec then
      res := res || jsonb_build_object(sec, cur -> sec);
      continue;
    end if;
    lines := p_defs -> sec;
    if jsonb_typeof(lines) <> 'array' then
      raise exception 'quest_config_invalid' using errcode = 'P0001';
    end if;
    if sec <> 'achievements' and jsonb_array_length(lines) > 12 then
      raise exception 'quest_config_invalid' using errcode = 'P0001';
    end if;
    ids := '{}';
    kinds := '{}';
    for l in select t.e from jsonb_array_elements(lines) with ordinality as t(e, i) order by t.i loop
      c := private.quest_line(sec, l);
      if c is null or (c ->> 'id') = any (ids) or (sec = 'achievements' and (c ->> 'type') = any (kinds)) then
        raise exception 'quest_config_invalid' using errcode = 'P0001';
      end if;
      ids := ids || (c ->> 'id');
      kinds := kinds || (c ->> 'type');
    end loop;
    -- 있던 줄은 지우지 못하고 종류도 그대로
    if exists (select 1 from jsonb_array_elements(cur -> sec) o
                where not exists (select 1 from jsonb_array_elements(lines) n
                                   where n ->> 'id' = o ->> 'id' and n ->> 'type' = o ->> 'type')) then
      raise exception 'quest_config_invalid' using errcode = 'P0001';
    end if;
    res := res || jsonb_build_object(sec, (select coalesce(jsonb_agg(private.quest_line(sec, t.e) order by t.i), '[]'::jsonb)
                                             from jsonb_array_elements(lines) with ordinality as t(e, i)));
  end loop;
  if char_length(res::text) > 8192 then                                   -- app_config 'quests' 값 길이 한도
    raise exception 'quest_config_invalid' using errcode = 'P0001';
  end if;
  insert into public.app_config (key, value, updated_at) values ('quests', res::text, now())
    on conflict (key) do update set value = excluded.value, updated_at = excluded.updated_at;
  perform private.admin_note('quests', res);
  return res;
end
$$;

-- ---------------------------------------------------------------------------
-- 플레이 기록 종류에 'quest' ({"grant", "gems", "daily": [...], "ach": {id: [이전 upto, 새 upto]}})
-- ---------------------------------------------------------------------------
create or replace function private.game_log_kinds()
returns text[]
language sql immutable set search_path = ''
as $$
  select array['gacha', 'buy', 'sell', 'exchange', 'mail', 'arcade', 'sync', 'season', 'import', 'reset', 'revert', 'debug', 'quest']
$$;

-- ---------------------------------------------------------------------------
-- 실행 권한
-- ---------------------------------------------------------------------------
revoke all on function private.quest_daily_types(), private.quest_ach_types(), private.quest_default(),
  private.quest_int(jsonb, bigint, bigint), private.quest_line(text, jsonb), private.quest_clean(jsonb), private.quest_cfg(),
  private.quest_num(jsonb), private.ach_progress(jsonb, bigint, text, numeric), private.quest_daily_progress(text, jsonb, int),
  private.quest_arcade_today(uuid), private.quest_seed(uuid, jsonb)
  from public, anon, authenticated;
revoke all on function public.quest_config() from public, anon, authenticated;
grant execute on function public.quest_config() to anon, authenticated;
revoke all on function public.quest_state(), public.quest_claim(text[], text[], jsonb), public.quest_ack(bigint[]),
  public.admin_set_quests(jsonb) from public, anon, authenticated;
grant execute on function public.quest_state(), public.quest_claim(text[], text[], jsonb), public.quest_ack(bigint[]),
  public.admin_set_quests(jsonb) to authenticated;
