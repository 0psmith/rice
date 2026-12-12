-- 도전과제: 한 번에 한 단계씩 받기, '만렙 찍은 작물 개수' 과제 (이슈 #207). 앞 파일 20261231000000_quests.sql 의 함수를 고칩니다.
--
-- 1. quest_claim 에 넷째 인자 p_all (기본 거짓). 거짓이면 도전과제는 과제마다 한 단계만 받고(앱 [수령]), 참이면 쌓인 단계를 모두 받습니다
--    (앱 [모두 받기]: 한 번의 호출, grant 한 줄). 일일 퀘스트는 그대로입니다.
--    새 upto = greatest(upto, (have + 받은 단계 수) * step). 한 단계면 다음 문턱, 모두면 예전과 같은 top * step.
--    인자가 늘어 예전 함수(text[], text[], jsonb)를 지우고 새로 만듭니다. p_all 을 보내지 않는 예전 앱(2.13.x)도 같은 이름 인자로 그대로
--    불리며 한 단계만 받습니다(받은 뒤 quest_state 를 다시 읽으므로 남은 단계는 다음 [수령]·[모두 받기]로 받음).
-- 2. 새 도전과제 종류 crop_max: 진행도 = 만렙(그 작물 레벨표의 마지막 레벨)에 닿은 작물 수.
--    서버는 내장 작물 표를 모르므로 작물마다의 만렙은 서버 콘텐츠(public.content 의 crop 줄, 예약 중이면 prev)의 레벨표 길이, 없으면
--    private.crop_level_max() (앱 내장 작물 표의 만렙, tests/test_server_rules.py 가 같은지 확인). 배경 모음처럼 앱이 센 수(p_progress)와
--    서버가 센 수 중 작은 쪽을 씁니다(앱은 지금 작물 표에 있는 작물만 셈). 그래서 ach_progress 는 표를 읽어 immutable 이 아니라 stable.
--    기본 설정 줄은 {"id": "crop_max", "type": "crop_max", "name": "만렙 찍은 작물 개수", "step": 1, "gems": 10} (max 없음:
--    앱이 작물 표의 작물 수를 최대 단계로 보이고, 서버는 진행도가 작물 수를 넘지 못하므로 따로 막지 않음).
-- 3. 이미 저장된 설정(app_config 'quests')에 crop_max 줄이 없으면 도전과제 끝에 더합니다(정책 번호가 올라 켜 있는 앱이 받음).
--    값이 깨졌거나 없으면 서버는 기본값을 쓰므로 그대로 둡니다.
--
-- 알고 있는 빈틈: 이 줄을 모르는 예전 앱(2.13.x)의 관리 창은 설정을 정리하며 crop_max 줄을 빼고 보내므로, 그 앱으로 퀘스트 탭을 [적용]하면
-- '있던 줄을 지움'으로 거절됩니다(quest_config_invalid). 관리자는 새 앱으로 고칩니다. 일반 사용자의 예전 앱은 모르는 줄을 조용히 뺍니다.

-- ---------------------------------------------------------------------------
-- 범위·기본값 (앱 core/balance/quests.py 의 ACH_STEPS·DEFAULT_QUESTS)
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
         ('crop_max', 1, 100)
$$;

-- 기본 설정. 앱 DEFAULT_QUESTS 와 같은 JSON (tests/test_server_rules.py 가 $q$ 사이를 읽어 비교)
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
    {"id": "crop_max", "type": "crop_max", "name": "만렙 찍은 작물 개수", "step": 1, "gems": 10}
  ]
}$q$::jsonb
$$;

-- ---------------------------------------------------------------------------
-- 작물 만렙
-- ---------------------------------------------------------------------------
-- 앱 내장 작물 표의 만렙 (모든 내장 작물의 레벨표 길이, core/balance/crops.py). 레벨디자인이 바뀌면 이 값을 새 마이그레이션으로 고칩니다
-- (tests/test_server_rules.py 가 앱 표와 같은지 확인).
create function private.crop_level_max()
returns bigint
language sql immutable set search_path = ''
as $$
  select 50::bigint
$$;

-- 작물(농장 crops[].id = 작물 이름)의 만렙: 서버 콘텐츠 crop 줄의 레벨표 길이 (예약 중이면 지금 적용 중인 prev 의 것), 없으면 내장 만렙
create function private.crop_top_level(p_name text)
returns bigint
language sql stable security definer set search_path = ''
as $$
  select coalesce(
    (select jsonb_array_length(x.d -> 'levels')
       from (select case when c.effective_at > now() then c.prev -> 'data' else c.data end as d
               from public.content c where c.kind = 'crop') x
      where x.d ->> 'name' = p_name and jsonb_typeof(x.d -> 'levels') = 'array'
      limit 1),
    private.crop_level_max())
$$;

-- ---------------------------------------------------------------------------
-- 진행도 (앞 파일의 private.ach_progress 에 crop_max 를 더함, 나머지는 그대로)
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
  end if;
  return least(greatest(floor(n), 0), 1000000000000000)::bigint;
end
$$;

-- ---------------------------------------------------------------------------
-- 받기: p_all (거짓이면 도전과제는 과제마다 한 단계)
-- ---------------------------------------------------------------------------
drop function public.quest_claim(text[], text[], jsonb);

-- 받기. p_daily: 일일 id, p_ach: 도전과제 id (같은 id 는 한 번, 합쳐 64개까지), p_progress: {과제 id: 앱이 센 진행도}
-- (배경 모음·만렙 찍은 작물 개수만 씀), p_all: 참이면 도전과제의 쌓인 단계를 모두, 거짓이면 과제마다 한 단계.
-- 보석 수는 서버 설정으로 정함(앱이 보낸 값이 아님). 받은 것이 있고 보석이 0보다 크면 grant 한 줄.
create function public.quest_claim(p_daily text[], p_ach text[], p_progress jsonb default null, p_all boolean default false)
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
      if not coalesce(p_all, false) then
        ready := 1;                                         -- [수령]: 한 번에 한 단계 (이슈 #207)
      end if;
      new_upto := greatest(cur, (have + ready) * step);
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

-- ---------------------------------------------------------------------------
-- 저장된 설정에 crop_max 줄 더하기 (없을 때만)
-- ---------------------------------------------------------------------------
do $$
declare
  v    jsonb;
  line jsonb := (select e from jsonb_array_elements(private.quest_default() -> 'achievements') e where e ->> 'type' = 'crop_max');
begin
  begin
    select c.value::jsonb into v from public.app_config c where c.key = 'quests';
  exception when others then
    v := null;
  end;
  if v is null or jsonb_typeof(v) <> 'object' or jsonb_typeof(v -> 'achievements') is distinct from 'array' then
    return;                                                 -- 없거나 깨짐: 서버가 기본값(crop_max 포함)을 씀
  end if;
  if exists (select 1 from jsonb_array_elements(v -> 'achievements') e
              where e ->> 'type' = 'crop_max' or e ->> 'id' = 'crop_max') then
    return;
  end if;
  v := jsonb_set(v, '{achievements}', (v -> 'achievements') || jsonb_build_array(line));
  if char_length(v::text) > 8192 then                       -- app_config 'quests' 값 길이 한도
    return;
  end if;
  update public.app_config c set value = v::text, updated_at = now() where c.key = 'quests';
end
$$;

-- ---------------------------------------------------------------------------
-- 실행 권한
-- ---------------------------------------------------------------------------
revoke all on function private.crop_level_max(), private.crop_top_level(text) from public, anon, authenticated;
revoke all on function public.quest_claim(text[], text[], jsonb, boolean) from public, anon, authenticated;
grant execute on function public.quest_claim(text[], text[], jsonb, boolean) to authenticated;
