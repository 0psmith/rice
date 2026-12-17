-- 세트 도전과제 (이슈 #262, 설계 docs/plans/2026-12-17-세트-도전과제.md):
-- 관리자가 정한 아이템을 모으면 보석·아이템을 한 번 받음. 콘텐츠 관리 창의 '도전과제' 탭이 등록·수정·삭제합니다.
-- 숫자 범위는 앱 core/balance/quests.py 와 같습니다 (tests/test_server_rules.py 가 확인).

-- ---------------------------------------------------------------------------
-- 1. 표
-- ---------------------------------------------------------------------------
create table public.quest_sets (
  id         bigint generated always as identity primary key,   -- 앱에 보이는 id 는 'set_<id>' (quest_ach.ach_id). 다시 쓰지 않음
  name       text not null,
  need       jsonb not null,                                    -- 모을 것 [{"kind", "id"}]
  need_count int not null,                                      -- 그중 몇 개를 모으면 되는지
  gems       int not null default 0,
  items      jsonb not null default '[]'::jsonb,                -- 보상 물건 [{"kind", "id", "n"}] (도전과제와 같은 모양)
  hidden     boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  updated_by uuid references auth.users (id) on delete set null,
  deleted_at timestamptz                                        -- 지움 표시 (받은 기록이 가리키므로 줄은 남김)
);
alter table public.quest_sets enable row level security;        -- 정책 없음: RPC 로만
revoke all on public.quest_sets from anon, authenticated;
grant select on public.quest_sets to service_role;

-- 바뀌면 정책 번호를 올려 켜 있는 앱이 다시 받게 함
create trigger policy_bump after insert or update or delete on public.quest_sets
  for each row execute function private.policy_bump();

-- ---------------------------------------------------------------------------
-- 2. 규칙
-- ---------------------------------------------------------------------------
-- 모을 것 목록이 맞는지: 1~30줄, 줄마다 칸이 정확히 kind·id, 같은 (kind, id) 는 한 번
create function private.set_need_ok(p_need jsonb)
returns boolean
language plpgsql immutable set search_path = ''
as $$
begin
  if p_need is null or jsonb_typeof(p_need) <> 'array' or jsonb_array_length(p_need) not between 1 and 30 then
    return false;
  end if;
  if exists (select 1 from jsonb_array_elements(p_need) e(v) where jsonb_typeof(e.v) <> 'object') then
    return false;
  end if;
  return not exists (
           select 1 from jsonb_array_elements(p_need) e(v)
            where (select count(*) from jsonb_object_keys(e.v)) <> 2
               or jsonb_typeof(e.v -> 'kind') is distinct from 'string'
               or (e.v ->> 'kind') not in ('animal', 'skin', 'effect', 'frame')
               or jsonb_typeof(e.v -> 'id') is distinct from 'string'
               or (e.v ->> 'id') !~ '^[a-z0-9_]{1,32}$')
     and (select count(*) = count(distinct e.v) from jsonb_array_elements(p_need) e(v));
end
$$;

-- 농장이 모을 것 중 몇 개를 가졌는지. 동물은 1마리 이상, 나머지는 영구로 가진 목록 (기간제 rent 는 세지 않음)
create function private.set_owned(p_farm jsonb, p_need jsonb)
returns int
language sql immutable set search_path = ''
as $$
  select count(*)::int from jsonb_array_elements(p_need) e(v)
   where case e.v ->> 'kind'
           when 'animal' then coalesce(private.quest_num(p_farm -> 'animals' -> (e.v ->> 'id')), 0) >= 1
           when 'skin'   then jsonb_typeof(p_farm -> 'skins') = 'array' and (p_farm -> 'skins') ? (e.v ->> 'id')
           when 'effect' then jsonb_typeof(p_farm -> 'effects') = 'array' and (p_farm -> 'effects') ? (e.v ->> 'id')
           when 'frame'  then jsonb_typeof(p_farm -> 'frames') = 'array' and (p_farm -> 'frames') ? (e.v ->> 'id')
           else false end
$$;

-- 'set_12' -> 12 (모양이 다르면 null)
create function private.set_no(p_id text)
returns bigint
language sql immutable set search_path = ''
as $$
  select case when p_id ~ '^set_[1-9][0-9]{0,17}$' then substr(p_id, 5)::bigint end
$$;

-- 앱에 주는 한 줄
create function private.set_json(s public.quest_sets)
returns jsonb
language sql stable set search_path = ''
as $$
  select jsonb_build_object('id', 'set_' || s.id, 'name', s.name, 'need', s.need, 'count', s.need_count,
                            'gems', s.gems, 'items', s.items)
         || case when s.hidden then '{"hidden": true}'::jsonb else '{}'::jsonb end
$$;

-- quest_claim 이 도전과제 줄처럼 쓰는 모양 (한 번만: step 1, max 1). 없거나 지운 세트면 null
create function private.set_line(p_id text)
returns jsonb
language sql stable security definer set search_path = ''
as $$
  select private.set_json(s) || '{"type": "set", "step": 1, "max": 1}'::jsonb
    from public.quest_sets s where s.id = private.set_no(p_id) and s.deleted_at is null
$$;

-- ---------------------------------------------------------------------------
-- 3. 설정과 받기
-- ---------------------------------------------------------------------------
-- 지금 설정 (누구나). 앞 정의에 더한 것: 숨기지 않은 세트 "sets" (예전 앱은 모르는 칸이라 무시)
create or replace function public.quest_config()
returns jsonb
language sql stable security definer set search_path = ''
as $$
  select private.quest_cfg() || jsonb_build_object('sets',
    coalesce((select jsonb_agg(private.set_json(s) order by s.id) from public.quest_sets s
               where s.deleted_at is null and not s.hidden), '[]'::jsonb))
$$;

-- 받기 (앞 정의 20270101000040_quest_items.sql 에 더한 것: 도전과제에 없는 id 는 세트에서 찾고, 서버 기록으로 채웠는지 셈)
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
      line := private.set_line(qid);                        -- 세트 도전과제 (이슈 #262)
    end if;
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
    if line ->> 'type' = 'set' then                          -- 채웠는지만 (0/1): 필요 수를 바꿔도 다시 받지 못함
      prog := case when private.set_owned(f, line -> 'need') >= (line ->> 'count')::int then 1 else 0 end;
    elsif (line ->> 'type') = any (private.quest_server_kinds()) then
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
-- 4. 관리자
-- ---------------------------------------------------------------------------
-- 세트 목록 (숨긴 것 포함, 지운 것은 뺌) + claimed: 받은 사람 수
create function public.admin_sets()
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  return coalesce((select jsonb_agg(private.set_json(s) || jsonb_build_object('claimed',
                            (select count(*) from public.quest_ach a where a.ach_id = 'set_' || s.id and a.upto >= 1)) order by s.id)
                     from public.quest_sets s where s.deleted_at is null), '[]'::jsonb);
end
$$;

-- 저장 (p_id 가 null 이면 새로 만듦). p_def: {"name", "need", "count", "gems", "items"[, "hidden"]}. 저장한 줄을 돌려줌
create function public.admin_save_set(p_id text, p_def jsonb)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  v_name   text;
  v_count  bigint;
  v_gems   bigint;
  v_hidden boolean;
  res      public.quest_sets;
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  if p_def is null or jsonb_typeof(p_def) <> 'object' or jsonb_typeof(p_def -> 'name') is distinct from 'string'
     or not private.set_need_ok(p_def -> 'need') or not coalesce(private.quest_items_ok(p_def -> 'items'), false)
     or jsonb_typeof(coalesce(p_def -> 'hidden', 'false'::jsonb)) <> 'boolean' then
    raise exception 'set_invalid' using errcode = 'P0001';
  end if;
  v_name := btrim(p_def ->> 'name');
  v_count := private.quest_int(p_def -> 'count', 1, jsonb_array_length(p_def -> 'need'));
  v_gems := private.quest_int(p_def -> 'gems', 0, 1000);
  v_hidden := coalesce((p_def ->> 'hidden')::boolean, false);
  if char_length(v_name) not between 1 and 20 or v_count is null or v_gems is null
     or (v_gems = 0 and jsonb_array_length(p_def -> 'items') = 0) then
    raise exception 'set_invalid' using errcode = 'P0001';
  end if;
  if p_id is null then
    perform pg_advisory_xact_lock(hashtextextended('quest_sets', 0));        -- 동시에 만들어도 40개를 넘지 않게
    if (select count(*) from public.quest_sets s where s.deleted_at is null) >= 40 then
      raise exception 'set_limit' using errcode = 'P0001';
    end if;
    insert into public.quest_sets (name, need, need_count, gems, items, hidden, updated_by)
      values (v_name, p_def -> 'need', v_count, v_gems, p_def -> 'items', v_hidden, auth.uid())
      returning * into res;
  else
    update public.quest_sets s
       set name = v_name, need = p_def -> 'need', need_count = v_count, gems = v_gems, items = p_def -> 'items',
           hidden = v_hidden, updated_at = now(), updated_by = auth.uid()
     where s.id = private.set_no(p_id) and s.deleted_at is null
     returning * into res;
    if not found then
      raise exception 'set_missing' using errcode = 'P0001';
    end if;
  end if;
  perform private.admin_note('set_save', private.set_json(res));
  return private.set_json(res);
end
$$;

-- 지우기: 목록에서 빠지고 더 받을 수 없음. 이미 준 보상과 받은 기록은 그대로
create function public.admin_delete_set(p_id text)
returns void
language plpgsql security definer set search_path = ''
as $$
declare
  res public.quest_sets;
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  update public.quest_sets s set deleted_at = now(), updated_at = now(), updated_by = auth.uid()
   where s.id = private.set_no(p_id) and s.deleted_at is null
   returning * into res;
  if not found then
    raise exception 'set_missing' using errcode = 'P0001';
  end if;
  perform private.admin_note('set_delete', private.set_json(res));
end
$$;

-- ---------------------------------------------------------------------------
-- 5. 권한
-- ---------------------------------------------------------------------------
revoke all on function private.set_need_ok(jsonb), private.set_owned(jsonb, jsonb), private.set_no(text),
  private.set_json(public.quest_sets), private.set_line(text) from public, anon, authenticated;
revoke all on function public.admin_sets(), public.admin_save_set(text, jsonb), public.admin_delete_set(text)
  from public, anon, authenticated;
grant execute on function public.admin_sets(), public.admin_save_set(text, jsonb), public.admin_delete_set(text) to authenticated;
