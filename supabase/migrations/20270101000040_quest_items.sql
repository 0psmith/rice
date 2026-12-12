-- 도전과제 물건 보상과 1회성 과제 8개 (이슈 #224). 설계: docs/plans/2026-12-13-도전과제-물건-보상.md
-- 앞 파일 20261231000000_quests.sql·20261231000010_quest_stage.sql 의 함수를 고칩니다.
--
-- 1. 도전과제 설정 줄의 보상 물건 items (선택): 운영 우편 물건과 같은 모양 [{"kind", "id", "n"}], 종류는 동물·스킨(배경)·효과·테두리,
--    5줄까지, id 는 1~32자의 [a-z0-9_], n 은 1~100 (스킨·효과·테두리는 1). 검사는 private.quest_items_ok, 앱 core/quest.py 의 clean_items.
--    한 단계를 받을 때마다 보석과 물건을 같이 받습니다. 일일·주간 줄의 items 는 모르는 칸처럼 뺍니다.
-- 2. 1회성 과제 종류 (단계 1, 최대 1. 설정에 다른 max 를 적어도 1): keys_reach(평생 타자, 목표는 단계 간격 step 10,000~1억),
--    showcase_animal·showcase_crop·frame_set(대표 동물·작물·테두리를 정함), animal_screen·animal_taskbar(화면 안·작업표시줄 동물을 켬),
--    friend_first(친구가 생김), friend_visit(친구 농장을 봄). 앱은 도전과제 탭 맨 위에 보입니다.
--    - keys_reach·animal_screen·animal_taskbar 는 올라온 농장으로 셉니다(private.ach_progress): 평생 타자 counts.keys,
--      농장 quest.seen 의 'animal_screen'·'animal_taskbar'(앱 Game.toggle_animal 이 켤 때 남김) 또는 지금 켜 둔 동물(animal_on·walk_on).
--      keys_reach 는 타자(keys) 도전과제와 달리 소급합니다(이미 넘은 사람은 바로 받음).
--    - 대표·친구(private.quest_server_kinds())는 서버 기록으로 셉니다(private.quest_server_progress, 0 또는 1): showcase 줄의 animals·crop·frame,
--      accepted 인 friendships, quest_marks 의 'friend_visit'.
-- 3. quest_marks(user_id, mark): 서버가 남기는 평생 표시. 지금은 friend_farm(other) 이 남이 아닌 친구 농장을 보여 줄 때 'friend_visit'.
--    그래서 friend_farm 은 stable 이 아니라 volatile 로 다시 만듭니다 (앞 정의 20270101000030_frame.sql 그대로, 표시 한 줄만 더함).
--    관리자 전체 초기화(admin_full_reset)는 퀘스트 기록과 같이 이 표도 지웁니다 (주인 결정: '새 계정처럼 느껴지게').
--    그래서 아래 7 에서 admin_full_reset 을 20270101000000_full_reset.sql 그대로 다시 만들고 delete 한 줄만 더합니다.
--    친구(friendships)는 남으므로 초기화 뒤 '처음으로 친구 등록하기'는 바로 다시 받을 수 있고, '친구농장 구경해보기'는 다시 구경해야 함.
-- 4. quest_grants.items (jsonb, 기본 []): 그 grant 로 받은 물건. quest_claim 의 grant 와 quest_state 의 pending 줄에 물건이 있을 때만
--    "items" 칸을 붙입니다 (예전 앱은 모르는 칸이라 보석만 넣음, 아래 빈틈). 같은 (종류, id) 는 한 줄로 합치고 동물은 100마리씩 나눔.
--    grant 는 보석이 0 이어도 물건이 있으면 만듭니다 (날다람쥐 과제는 보석 0).
-- 5. quest_state 에 "progress": {대표·친구 종류: 0 또는 1} (앱이 진행도를 보임).
-- 6. 기본 설정(private.quest_default)에 8줄을 더하고, 이미 저장된 설정(app_config 'quests')에 없는 종류·id 의 줄을 도전과제 끝에 더합니다
--    (20261231000010_quest_stage.sql 의 crop_max 와 같은 방식, 8192자를 넘으면 더하지 않음). 정책 번호가 올라 켜 있는 앱이 받습니다.
-- 7. admin_full_reset 이 quest_marks 도 지움 (3 참고).
--
-- 알고 있는 빈틈:
-- - 예전 앱(이 종류를 모름)은 1회성 줄을 설정에서 빼고 보이지 않으므로 받지 못합니다. 관리자가 보통 과제에 물건을 붙이면 예전 앱은
--   보석만 넣고 grant 를 알리므로 물건을 잃습니다 -> 게시 뒤 min_app_version 을 올립니다.
-- - 예전 앱의 관리 창은 설정을 정리하며 새 줄을 빼고 보내므로 퀘스트 탭 [적용]이 '있던 줄을 지움'으로 거절됩니다(crop_max 때와 같음).

-- ---------------------------------------------------------------------------
-- 1. 범위·종류·기본값 (앱 core/balance/quests.py 의 ACH_STEPS·ONE_TIME_KINDS·SERVER_KINDS·DEFAULT_QUESTS)
-- ---------------------------------------------------------------------------
create or replace function private.quest_ach_types()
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
         ('crop_levels', 1, 100),
         ('crop_max', 1, 100),
         ('keys_reach', 10000, 100000000),
         ('showcase_animal', 1, 1),
         ('showcase_crop', 1, 1),
         ('frame_set', 1, 1),
         ('animal_screen', 1, 1),
         ('animal_taskbar', 1, 1),
         ('friend_first', 1, 1),
         ('friend_visit', 1, 1)
$$;

-- 1회성 과제 종류 (최대 단계 1 고정). 앱 ONE_TIME_KINDS
create function private.quest_one_time_kinds()
returns text[]
language sql immutable set search_path = ''
as $$
  select array['keys_reach', 'showcase_animal', 'showcase_crop', 'frame_set', 'animal_screen', 'animal_taskbar',
               'friend_first', 'friend_visit']
$$;

-- 진행도를 서버 기록으로 세는 종류. 앱 SERVER_KINDS
create function private.quest_server_kinds()
returns text[]
language sql immutable set search_path = ''
as $$
  select array['showcase_animal', 'showcase_crop', 'frame_set', 'friend_first', 'friend_visit']
$$;

create or replace function private.quest_default()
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
    {"id": "crop_levels", "type": "crop_levels", "name": "작물 레벨업", "step": 1, "gems": 2},
    {"id": "crop_max", "type": "crop_max", "name": "만렙 찍은 작물 개수", "step": 1, "gems": 10},
    {"id": "keys_reach", "type": "keys_reach", "name": "타자 950,914회 달성", "step": 950914, "gems": 0, "max": 1,
     "items": [{"kind": "animal", "id": "flying_squirrel", "n": 1}]},
    {"id": "showcase_animal", "type": "showcase_animal", "name": "대표동물 등록해보기", "step": 1, "gems": 5, "max": 1},
    {"id": "showcase_crop", "type": "showcase_crop", "name": "대표작물 등록해보기", "step": 1, "gems": 5, "max": 1},
    {"id": "frame_set", "type": "frame_set", "name": "테두리 적용해보기", "step": 1, "gems": 5, "max": 1},
    {"id": "animal_screen", "type": "animal_screen", "name": "화면 안 동물 등록해보기", "step": 1, "gems": 5, "max": 1},
    {"id": "animal_taskbar", "type": "animal_taskbar", "name": "작업표시줄 동물 등록해보기", "step": 1, "gems": 5, "max": 1},
    {"id": "friend_first", "type": "friend_first", "name": "처음으로 친구 등록하기", "step": 1, "gems": 5, "max": 1},
    {"id": "friend_visit", "type": "friend_visit", "name": "친구농장 구경해보기", "step": 1, "gems": 5, "max": 1}
  ]
}$q$::jsonb
$$;

-- 도전과제 보상 물건 목록이 규칙에 맞는지. 앱 core/quest.py 의 clean_items (QUEST_ITEM_KINDS, QUEST_ITEMS_MAX)
create function private.quest_items_ok(p_items jsonb)
returns boolean
language sql immutable set search_path = ''
as $$
  select p_items is not null and jsonb_typeof(p_items) = 'array' and jsonb_array_length(p_items) <= 5
     and not exists (
       select 1 from jsonb_array_elements(p_items) e(v)
        where jsonb_typeof(e.v) <> 'object'
           or (select count(*) from jsonb_object_keys(e.v)) <> 3
           or jsonb_typeof(e.v -> 'kind') is distinct from 'string'
           or (e.v ->> 'kind') not in ('animal', 'skin', 'effect', 'frame')
           or jsonb_typeof(e.v -> 'id') is distinct from 'string'
           or (e.v ->> 'id') !~ '^[a-z0-9_]{1,32}$'
           or private.quest_int(e.v -> 'n', 1, case when e.v ->> 'kind' = 'animal' then 100 else 1 end) is null)
$$;

-- 설정 한 줄을 정리한 것 (이상하면 null). 앞 정의(20261231000000_quests.sql)에 더한 것: 1회성 종류는 max 1,
-- 도전과제의 items 는 선택(null 이면 없는 것, 빈 목록이면 뺌, 규칙에 어긋나면 줄 전체가 null). 앱 clean_line 과 같은 규칙.
create or replace function private.quest_line(p_section text, l jsonb)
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
  if ach and (l ->> 'type') = any (private.quest_one_time_kinds()) then
    res := res || '{"max": 1}'::jsonb;                  -- 1회성: 한 번만 받음
  end if;
  if ach and l ? 'items' and jsonb_typeof(l -> 'items') <> 'null' then
    if not private.quest_items_ok(l -> 'items') then
      return null;
    end if;
    if jsonb_array_length(l -> 'items') > 0 then
      res := res || jsonb_build_object('items',
        (select jsonb_agg(jsonb_build_object('kind', it -> 'kind', 'id', it -> 'id',
                                             'n', private.quest_int(it -> 'n', 1, 100)) order by o)
           from jsonb_array_elements(l -> 'items') with ordinality t(it, o)));
    end if;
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

-- ---------------------------------------------------------------------------
-- 2. 진행도: 올라온 농장으로 세는 새 종류 (앞 정의에 keys_reach·animal_screen·animal_taskbar 를 더함, 나머지는 그대로)
-- ---------------------------------------------------------------------------
create or replace function private.ach_progress(p_farm jsonb, p_level bigint, p_kind text, p_hint numeric default null)
returns bigint
language plpgsql stable set search_path = ''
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
  elsif p_kind = 'crop_max' then
    -- 만렙에 닿은 작물 수 (같은 이름은 한 번). 앱이 센 수(지금 작물 표에 있는 작물만)가 작으면 그 수
    arr := case when jsonb_typeof(f -> 'crops') = 'array' then f -> 'crops' else '[]'::jsonb end;
    select count(distinct e ->> 'id') into n from jsonb_array_elements(arr) e
     where jsonb_typeof(e) = 'object' and jsonb_typeof(e -> 'id') = 'string'
       and private.quest_num(e -> 'level') >= private.crop_top_level(e ->> 'id');
    if p_hint is not null then
      n := least(n, greatest(floor(p_hint), 0));
    end if;
  elsif p_kind = 'auto' then
    n := case when seen ? 'auto' or (f -> 'auto') = 'true'::jsonb then 1 else 0 end;
  elsif p_kind = 'basket_full' then
    n := case when seen ? 'basket_full' then 1 else 0 end;
  elsif p_kind = 'keys_reach' then
    n := private.quest_num(f #> '{counts,keys}');
  elsif p_kind = 'animal_screen' then                 -- 켠 적 있음(seen) 또는 지금 켜 둔 동물이 있음
    n := case when seen ? 'animal_screen'
                   or (jsonb_typeof(f -> 'animal_on') = 'array' and jsonb_array_length(f -> 'animal_on') > 0) then 1 else 0 end;
  elsif p_kind = 'animal_taskbar' then
    n := case when seen ? 'animal_taskbar'
                   or (jsonb_typeof(f -> 'walk_on') = 'array' and jsonb_array_length(f -> 'walk_on') > 0) then 1 else 0 end;
  end if;
  return least(greatest(floor(n), 0), 1000000000000000)::bigint;
end
$$;

-- ---------------------------------------------------------------------------
-- 3. 서버가 남기는 평생 표시와 서버 기록으로 세는 진행도
-- ---------------------------------------------------------------------------
create table public.quest_marks (
  user_id    uuid not null references auth.users (id) on delete cascade,
  mark       text not null check (mark ~ '^[a-z][a-z0-9_]{0,31}$'),
  created_at timestamptz not null default now(),
  primary key (user_id, mark)
);
alter table public.quest_marks enable row level security;
revoke all on public.quest_marks from anon, authenticated;
grant select, insert, update, delete on public.quest_marks to service_role;

-- 대표·친구 과제의 진행도 (0 또는 1)
create function private.quest_server_progress(p_user uuid, p_kind text)
returns bigint
language sql stable security definer set search_path = ''
as $$
  select case p_kind
    when 'showcase_animal' then
      (select count(*) from public.showcase s where s.user_id = p_user and cardinality(s.animals) > 0)
    when 'showcase_crop' then
      (select count(*) from public.showcase s where s.user_id = p_user and s.crop is not null)
    when 'frame_set' then
      (select count(*) from public.showcase s where s.user_id = p_user and s.frame is not null)
    when 'friend_first' then
      (select least(count(*), 1) from public.friendships f
        where f.status = 'accepted' and (f.requester = p_user or f.addressee = p_user))
    when 'friend_visit' then
      (select count(*) from public.quest_marks m where m.user_id = p_user and m.mark = 'friend_visit')
    else 0 end::bigint
$$;

-- 친구 농장 보기 (앞 정의 20270101000030_frame.sql 그대로, 친구 농장을 본 표시만 더함. 표시를 남기므로 volatile)
create or replace function public.friend_farm(other uuid)
returns jsonb
language plpgsql volatile security definer set search_path = ''
as $$
declare
  me       uuid := auth.uid();
  st       public.stats;
  sc       public.showcase;
  has_sc   boolean;
  v_owned  text[];
  v_pick   text[] := '{}';
  v_show   text[];
  v_crop   text;
  v_level  int;
  v_frame  text;
  v_farm   jsonb;
  e        jsonb;
  n_crops  int := 0;
  n_skins  int := 0;
  n_fx     int := 0;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if other is distinct from me and not private.are_friends(me, other) then
    raise exception 'not_friend' using errcode = 'P0001';
  end if;
  if other is distinct from me then                 -- 1회성 도전과제 '친구농장 구경해보기' (이슈 #224): 친구 농장을 본 적 있음
    insert into public.quest_marks (user_id, mark) values (me, 'friend_visit') on conflict do nothing;
  end if;
  select * into st from public.stats s where s.user_id = other;
  if not found then
    return null;                                    -- 아직 서버에 올린 기록이 없음 (예전과 같음)
  end if;
  v_owned := coalesce(st.animals, '{}');
  select s.farm into v_farm from public.saves s where s.user_id = other;     -- 대표 작물 레벨·카드 수를 읽을 서버 기록
  -- 카드 요약의 수 (이슈 #210)
  if jsonb_typeof(v_farm -> 'crops') = 'array' then
    select count(distinct c.value ->> 'id')::int into n_crops
      from jsonb_array_elements(v_farm -> 'crops') c
     where jsonb_typeof(c.value) = 'object' and jsonb_typeof(c.value -> 'id') = 'string';
  end if;
  if jsonb_typeof(v_farm -> 'skins') = 'array' then
    select count(distinct x.value #>> '{}')::int into n_skins
      from jsonb_array_elements(v_farm -> 'skins') x
     where jsonb_typeof(x.value) = 'string';
  end if;
  if jsonb_typeof(v_farm -> 'effects') = 'array' then
    select count(distinct x.value #>> '{}')::int into n_fx
      from jsonb_array_elements(v_farm -> 'effects') x
     where jsonb_typeof(x.value) = 'string';
  end if;
  select * into sc from public.showcase x where x.user_id = other;
  has_sc := found;
  if has_sc then
    -- 대표 동물 중 지금도 가진 것 (고른 순서)
    select coalesce(array_agg(t.a order by t.i), '{}') into v_pick
      from unnest(sc.animals) with ordinality t(a, i)
     where t.a = any (v_owned);
    -- 대표 작물: 지금도 서버 기록에 있을 때만, 레벨도 같이
    if sc.crop is not null then
      if jsonb_typeof(v_farm -> 'crops') = 'array' then
        for e in select c.value from jsonb_array_elements(v_farm -> 'crops') c loop
          if jsonb_typeof(e) = 'object' and e ->> 'id' = sc.crop then
            v_crop := sc.crop;
            if jsonb_typeof(e -> 'level') = 'number' then
              if (e ->> 'level')::numeric between 1 and 1000
                 and (e ->> 'level')::numeric = trunc((e ->> 'level')::numeric) then
                v_level := (e ->> 'level')::numeric::int;
              end if;
            end if;
            exit;
          end if;
        end loop;
      end if;
    end if;
    -- 고른 테두리: 지금도 서버 기록에 있을 때만 (이슈 #222)
    if private.farm_has_frame(v_farm, sc.frame) then
      v_frame := sc.frame;
    end if;
  end if;
  v_show := case when cardinality(v_pick) > 0 then v_pick else v_owned[1:5] end;
  return (to_jsonb(st) - 'day_start' - 'day_base' - 'day_allow')
         || jsonb_build_object('keys_all', coalesce(st.keys_all, 0),
                               'clicks_all', coalesce(st.clicks_all, 0),
                               'crop_count', n_crops,
                               'skin_count', n_skins,
                               'effect_count', n_fx,
                               'animals', to_jsonb(coalesce(v_show, '{}')),
                               'showcase', case when has_sc
                                                then jsonb_build_object('crop', v_crop, 'crop_level', v_level,
                                                                        'animals', to_jsonb(v_pick))
                                           end,
                               'frame', v_frame,
                               'prestige', private.prestige_n(v_farm));
end
$$;

-- ---------------------------------------------------------------------------
-- 4. 받은 물건 기록과 상태·받기
-- ---------------------------------------------------------------------------
alter table public.quest_grants add column items jsonb not null default '[]'::jsonb;   -- [{"kind", "id", "n"}]

-- 상태 (앞 정의에 progress 와 pending 줄의 items 를 더함)
create or replace function public.quest_state()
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
    'progress', (select jsonb_object_agg(k, private.quest_server_progress(me, k)) from unnest(private.quest_server_kinds()) k),
    'pending', coalesce((select jsonb_agg(jsonb_build_object('id', g.id, 'gems', g.gems)
                                          || case when jsonb_array_length(g.items) > 0 then jsonb_build_object('items', g.items)
                                                  else '{}'::jsonb end
                                          order by g.id)
                           from public.quest_grants g
                          where g.user_id = me and g.delivered_at is null), '[]'::jsonb));
end
$$;

-- 받기 (앞 정의 20261231000010_quest_stage.sql 에 더한 것: 대표·친구 종류는 서버 기록으로 세고, 받은 단계의 물건을 grant 에 담음.
-- 보석이 0 이어도 물건이 있으면 grant 를 만들고, 돌려주는 grant 에 물건이 있으면 "items")
create or replace function public.quest_claim(p_daily text[], p_ach text[], p_progress jsonb default null, p_all boolean default false)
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
  items    jsonb := '[]'::jsonb;                       -- 받은 단계의 보상 물건 (단계 수만큼 n 을 곱함, 끝에서 합침)
  merged   jsonb := '[]'::jsonb;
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
    if (line ->> 'type') = any (private.quest_server_kinds()) then
      prog := private.quest_server_progress(me, line ->> 'type');      -- 대표·친구: 서버 기록으로 셈
    else
      prog := private.ach_progress(f, lvl, line ->> 'type', hint);
    end if;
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
      if not coalesce(p_all, false) then
        ready := 1;                                         -- [수령]: 한 번에 한 단계 (이슈 #207)
      end if;
      new_upto := greatest(cur, (have + ready) * step);
      update public.quest_ach a set upto = new_upto, updated_at = now()
       where a.user_id = me and a.ach_id = qid and a.upto = cur;
      gems := ready * (line ->> 'gems')::bigint;
      total := total + gems;
      if jsonb_typeof(line -> 'items') = 'array' then
        items := items || coalesce((select jsonb_agg(jsonb_build_object('kind', it -> 'kind', 'id', it -> 'id',
                                                                        'n', (it ->> 'n')::bigint * ready) order by o)
                                      from jsonb_array_elements(line -> 'items') with ordinality t(it, o)), '[]'::jsonb);
      end if;
      a_got := a_got || jsonb_build_object(qid, jsonb_build_array(cur, new_upto));
      done := done || to_jsonb(qid);
    end if;
    line := null;
  end loop;

  -- 물건 합치기: 같은 (종류, id) 는 한 줄 (동물은 수를 더하고 한 줄에 100마리씩 나눔, 스킨·효과·테두리는 1)
  select coalesce(jsonb_agg(jsonb_build_object('kind', m.k, 'id', m.i, 'n', least(100, m.t - (g.x - 1) * 100)) order by m.ord, g.x),
                  '[]'::jsonb)
    into merged
    from (select v ->> 'kind' as k, v ->> 'id' as i, min(o) as ord,
                 case when v ->> 'kind' = 'animal' then sum((v ->> 'n')::bigint) else 1 end as t
            from jsonb_array_elements(items) with ordinality e(v, o)
           group by v ->> 'kind', v ->> 'id') m
         cross join lateral generate_series(1, ceil(m.t / 100.0)::int) g(x);
  if total > 0 or jsonb_array_length(merged) > 0 then
    insert into public.quest_grants (user_id, gems, items, detail)
      values (me, total, merged, jsonb_build_object('day', today, 'daily', to_jsonb(d_got), 'ach', a_got))
      returning id into gid;
    update public.quest_daily_claims c set grant_id = gid
     where c.user_id = me and c.day = today and c.quest_id = any (d_got);
  end if;
  return jsonb_build_object('grant', case when gid is null then null
                                          else jsonb_build_object('id', gid, 'gems', total)
                                               || case when jsonb_array_length(merged) > 0 then jsonb_build_object('items', merged)
                                                       else '{}'::jsonb end end,
                            'done', done, 'refused', refused);
end
$$;

-- ---------------------------------------------------------------------------
-- 5. 저장된 설정에 새 1회성 줄 더하기 (그 종류·id 의 줄이 없을 때만)
-- ---------------------------------------------------------------------------
do $$
declare
  v    jsonb;
  add  jsonb;
begin
  begin
    select c.value::jsonb into v from public.app_config c where c.key = 'quests';
  exception when others then
    v := null;
  end;
  if v is null or jsonb_typeof(v) <> 'object' or jsonb_typeof(v -> 'achievements') is distinct from 'array' then
    return;                                                 -- 없거나 깨짐: 서버가 기본값(새 줄 포함)을 씀
  end if;
  select coalesce(jsonb_agg(d.e order by d.i), '[]'::jsonb) into add
    from jsonb_array_elements(private.quest_default() -> 'achievements') with ordinality d(e, i)
   where d.e ->> 'type' = any (private.quest_one_time_kinds())
     and not exists (select 1 from jsonb_array_elements(v -> 'achievements') o
                      where o ->> 'type' = d.e ->> 'type' or o ->> 'id' = d.e ->> 'id');
  if jsonb_array_length(add) = 0 then
    return;
  end if;
  v := jsonb_set(v, '{achievements}', (v -> 'achievements') || add);
  if char_length(v::text) > 8192 then                       -- app_config 'quests' 값 길이 한도
    return;
  end if;
  update public.app_config c set value = v::text, updated_at = now() where c.key = 'quests';
end
$$;

-- ---------------------------------------------------------------------------
-- 7. 관리자 전체 초기화: 20270101000000_full_reset.sql 그대로 + quest_marks 지우기
-- ---------------------------------------------------------------------------
create or replace function public.admin_full_reset(p_confirm text, p_min_version text)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  old_id   int;
  new_id   int;
  cur_v    text;
  n_arch   int;
  n_saves  int;
  n_wel    int;
  w_title  text := '달팽이 선물';
  w_body   text := E'쌀먹에 오신 것을 환영해요!\n새 기본 동물 달팽이를 한 마리 보내 드려요.';
  w_items  jsonb := '[{"kind": "animal", "id": "snail", "n": 1}]'::jsonb;
  mid      bigint;
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  if btrim(coalesce(p_confirm, '')) <> '전체 초기화' then
    raise exception 'reset_confirm_mismatch' using errcode = 'P0001';
  end if;
  if private.version_parts(p_min_version) is null then
    raise exception 'version_invalid' using errcode = 'P0001';
  end if;
  lock table public.seasons in exclusive mode;
  old_id := private.season_now();
  new_id := old_id + 1;

  -- 지난 기록 보관 (전체 순위 자리 포함, 예전 admin_start_season 과 같음)
  insert into public.season_archive (season, user_id, nickname, total, level, animal_count, flagged, rank, farm)
  select old_id, s.user_id, st.nickname, s.total, s.level, st.animal_count, st.flagged,
         rank() over (order by coalesce(st.flagged, false), s.level desc, s.total desc),
         s.farm
    from public.saves s left join public.stats st using (user_id)
  on conflict (season, user_id) do nothing;
  get diagnostics n_arch = row_count;

  insert into public.seasons (id, name, started_by) values (new_id, '초기화 ' || new_id, auth.uid());

  -- 서버 기록을 모두 새 농장으로 (트리거는 이 동안만 끔)
  alter table public.saves disable trigger user;
  update public.saves
     set farm = jsonb_build_object('season', new_id), total = 0, level = 1, season = new_id,
         absorbed = '{}'::jsonb, absorbed_gems = '{}'::jsonb, device_id = null, device_name = null, updated_at = now();
  get diagnostics n_saves = row_count;
  alter table public.saves enable trigger user;

  -- 같이 치기 우편함, 순위 요약·기간 순위, 퀘스트(서버 표시 quest_marks 포함), 대표, 오락실
  delete from public.press_inbox;
  delete from public.stats_daily;
  delete from public.stats;
  delete from public.quest_daily_claims;
  delete from public.quest_ach;
  delete from public.quest_grants;
  delete from public.quest_marks;                            -- 서버가 센 1회성 과제 표시 (이슈 #224)
  delete from public.showcase;
  delete from public.arcade_inbox;
  delete from public.arcade_weeks;
  delete from public.arcade_daily;
  delete from public.arcade_runs;

  -- 우편 전부 (mail_box·mail_welcome 은 cascade). 지울 환영 우편의 모양은 먼저 읽어 둠
  select m.title, m.body, m.items into w_title, w_body, w_items
    from private.mail_welcome x join public.mail m on m.id = x.mail_id
   order by m.id desc limit 1;
  if not found then
    w_title := '달팽이 선물';
    w_body := E'쌀먹에 오신 것을 환영해요!\n새 기본 동물 달팽이를 한 마리 보내 드려요.';
    w_items := '[{"kind": "animal", "id": "snail", "n": 1}]'::jsonb;
  end if;
  delete from public.mail;

  -- 환영 우편 새로 한 통 + 지금 프로필이 있는 모든 계정에게 (관리자 전체 우편과 같은 fan-out)
  insert into public.mail (title, body, items, to_all, created_by)
    values (w_title, w_body, w_items, true, null)
    returning id into mid;
  insert into private.mail_welcome (mail_id) values (mid);
  insert into public.mail_box (mail_id, user_id)
    select mid, p.user_id from public.profiles p
    on conflict do nothing;
  get diagnostics n_wel = row_count;
  update public.mail set recipients = n_wel where id = mid;

  -- 최소 버전: 예전 앱이 지난 농장을 다시 올리지 못하게 (낮추지는 않음)
  select c.value into cur_v from public.app_config c where c.key = 'min_app_version';
  if cur_v is null or private.version_parts(cur_v) is null
     or private.version_parts(p_min_version) > private.version_parts(cur_v) then
    insert into public.app_config (key, value, updated_at) values ('min_app_version', btrim(p_min_version), now())
      on conflict (key) do update set value = excluded.value, updated_at = excluded.updated_at;
  end if;

  perform private.admin_note('full_reset', jsonb_build_object('season', new_id, 'archived', n_arch, 'saves', n_saves,
                                                              'welcome', n_wel, 'min_version', btrim(p_min_version)));
  return jsonb_build_object('season', new_id, 'archived', n_arch, 'saves', n_saves, 'welcome', n_wel);
end
$$;

revoke all on function public.admin_full_reset(text, text) from public, anon, authenticated;
grant execute on function public.admin_full_reset(text, text) to authenticated;

-- ---------------------------------------------------------------------------
-- 실행 권한 (create or replace 한 함수는 권한이 그대로 남음)
-- ---------------------------------------------------------------------------
revoke all on function private.quest_one_time_kinds(), private.quest_server_kinds(), private.quest_items_ok(jsonb),
  private.quest_server_progress(uuid, text) from public, anon, authenticated;
