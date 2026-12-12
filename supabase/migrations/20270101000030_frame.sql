-- 테두리 (이슈 #222): 마이페이지 내 농장 카드에 덮어 그리는 새 꾸미기. 설계: docs/plans/2026-12-13-테두리.md
--
-- 1. 서버 콘텐츠 종류 'frame' (20261212000000_content.sql 의 content 표·버킷):
--    - content.kind 검사에 'frame' 을 더함. 칸은 'frame' 하나 (private.content_slots), 경로 frame/<id>/<파일> (private.content_path_ok,
--      content 버킷 정책도 이 함수를 씀). 정보(data)는 이름뿐이고 그림 크기(462x240 의 정수 배)는 앱(core/content.py)이 봄.
--    - 이 종류를 모르는 예전 앱은 content 행을 읽을 때 건너뜀 (net/content.py parse_row 가 모르는 kind 를 버림).
-- 2. 운영 우편 물건 종류에 'frame' 을 더함 (private.mail_items_ok, 20261222000000_mail.sql). 이 종류를 모르는 예전 앱은
--    받을 때 그 줄을 '이 앱에 없음'으로 건너뜀 (Game.grant). 받는 앱이 농장 frames 에 넣음.
-- 3. 대표(showcase)에 고른 테두리 frame 을 더함 (20261230000000_showcase.sql):
--    - showcase.frame: 테두리 id 또는 null (id 모양 검사).
--    - set_showcase(p_crop, p_animals, p_frame): 시그니처가 바뀌므로 예전 함수(text, text[])를 지우고 새로 만듦.
--      p_frame 을 보내지 않으면(null, 예전 앱) 저장된 테두리를 그대로 둠, '' 이면 테두리 없음, 그 밖에는 id 모양이어야 하고
--      내 서버 기록(saves.farm 의 frames 배열)에 있어야 함 (아니면 showcase_invalid / showcase_not_owned).
--      작물·동물·테두리가 모두 비면 줄을 지움 (대표를 정하지 않은 사람). 돌려주는 값에 frame 이 더해짐.
--    - my_showcase() -> {"crop", "animals", "frame"}. 앱은 frame 칸이 있는지로 서버가 테두리를 아는지 봄.
-- 4. friend_farm(other): 앞 정의(20270101000020_friend_card.sql)를 그대로 옮기고 'frame' 칸 하나만 더함:
--    그 사람이 고른 테두리 중 지금도 서버 기록(saves.farm 의 frames)에 있는 것, 아니면 null. 예전 앱은 모르는 칸이라 읽지 않음.
-- 관리자 전체 초기화(20270101000000_full_reset.sql)는 showcase 줄을 지우므로 테두리 선택도 같이 사라짐 (새 농장에는 frames 가 없음).

-- ---------------------------------------------------------------------------
-- 1. 서버 콘텐츠 종류 'frame'
-- ---------------------------------------------------------------------------
alter table public.content drop constraint if exists content_kind_check;
alter table public.content add constraint content_kind_check
  check (kind in ('skin', 'effect', 'font', 'crop', 'frame'));

create or replace function private.content_path_ok(path text)
returns boolean
language sql immutable set search_path = ''
as $$
  select coalesce(
    path ~ '^(skin|effect|font|crop|frame)/[a-z0-9_]{1,32}/[a-z0-9_.-]{1,80}\.(png|gif|ttf|otf)$',
    false)
$$;

create or replace function private.content_slots(k text)
returns text[]
language sql immutable set search_path = ''
as $$
  select case k
    when 'skin' then array['normal', 'mini']
    when 'effect' then array['normal', 'mini']
    when 'font' then array['font']
    when 'crop' then array['seed', 'growing', 'harvest']
    when 'frame' then array['frame']
    else array[]::text[] end
$$;

-- ---------------------------------------------------------------------------
-- 2. 운영 우편 물건 종류에 'frame'
-- ---------------------------------------------------------------------------
create or replace function private.mail_items_ok(p_items jsonb)
returns boolean
language sql immutable set search_path = ''
as $$
  select p_items is not null and jsonb_typeof(p_items) = 'array' and jsonb_array_length(p_items) <= 20
     and not exists (
       select 1 from jsonb_array_elements(p_items) e(v)
        where jsonb_typeof(e.v) <> 'object'
           or (select count(*) from jsonb_object_keys(e.v)) <> 3
           or jsonb_typeof(e.v -> 'kind') is distinct from 'string'
           or (e.v ->> 'kind') not in ('animal', 'skin', 'effect', 'font', 'crop', 'level', 'auto', 'basket',
                                       'boost', 'lboost', 'slot', 'walk_slot', 'frame')
           or jsonb_typeof(e.v -> 'id') is distinct from 'string'
           or (e.v ->> 'id') !~ '^[a-z0-9_]{0,32}$'
           or jsonb_typeof(e.v -> 'n') is distinct from 'number'
           or (e.v ->> 'n') !~ '^[0-9]{1,3}$'
           or (e.v ->> 'n')::int not between 1 and 100)
$$;

-- ---------------------------------------------------------------------------
-- 3. 대표에 고른 테두리
-- ---------------------------------------------------------------------------
alter table public.showcase add column frame text;
alter table public.showcase add constraint showcase_frame_shape check (frame is null or frame ~ '^[a-z0-9_]{1,32}$');

-- 서버 기록(saves.farm)의 frames 배열에 그 테두리가 있는지
create function private.farm_has_frame(p_farm jsonb, p_frame text)
returns boolean
language sql immutable set search_path = ''
as $$
  select p_frame is not null and jsonb_typeof(p_farm -> 'frames') = 'array'
     and exists (select 1 from jsonb_array_elements(p_farm -> 'frames') x
                  where jsonb_typeof(x.value) = 'string' and x.value #>> '{}' = p_frame)
$$;
revoke all on function private.farm_has_frame(jsonb, text) from public, anon, authenticated;

drop function public.set_showcase(text, text[]);

create function public.set_showcase(p_crop text default null, p_animals text[] default '{}', p_frame text default null)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  me        uuid := auth.uid();
  v_crop    text := nullif(p_crop, '');
  v_animals text[] := coalesce(p_animals, '{}');
  v_frame   text;
  v_farm    jsonb;
  v_found   boolean := false;
  a         text;
  e         jsonb;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if not exists (select 1 from public.profiles p where p.user_id = me) then
    raise exception 'no_profile' using errcode = 'P0001';
  end if;
  -- 모양: 동물은 1차원 5개까지, 같은 id 두 번 없음, id 모양(펫 id 와 같음). 작물 이름은 1~40자, 공백만은 안 됨.
  -- 테두리는 null(보내지 않음) / ''(없음) / id 모양
  if coalesce(array_ndims(v_animals), 1) <> 1 or cardinality(v_animals) > 5
     or (select count(distinct x) from unnest(v_animals) x) <> cardinality(v_animals)
     or exists (select 1 from unnest(v_animals) x where x is null or x !~ '^[a-z0-9_]{1,32}$')
     or (v_crop is not null and (char_length(v_crop) > 40 or btrim(v_crop) = ''))
     or (p_frame is not null and p_frame <> '' and p_frame !~ '^[a-z0-9_]{1,32}$') then
    raise exception 'showcase_invalid' using errcode = 'P0001';
  end if;
  -- 테두리: 보내지 않았으면(예전 앱) 저장된 것 그대로
  if p_frame is null then
    select s.frame into v_frame from public.showcase s where s.user_id = me;
  else
    v_frame := nullif(p_frame, '');
  end if;

  if v_crop is null and cardinality(v_animals) = 0 and v_frame is null then   -- 대표를 비움: 정하지 않은 사람으로
    delete from public.showcase s where s.user_id = me;
    return jsonb_build_object('crop', null, 'animals', '[]'::jsonb, 'frame', null);
  end if;

  -- 가진 것인지: 내 서버 기록(saves.farm)으로 봄 (기록이 없으면 아무것도 가지지 않은 것)
  select s.farm into v_farm from public.saves s where s.user_id = me;
  foreach a in array v_animals loop
    -- 숫자가 아닌 값은 바꾸지 않게 (case 로 순서를 정함)
    if (case when jsonb_typeof(v_farm -> 'animals' -> a) = 'number'
             then (v_farm -> 'animals' ->> a)::numeric < 1 else true end) then   -- 괄호: plpgsql IF 는 첫 THEN 에서 조건을 끊음
      raise exception 'showcase_not_owned' using errcode = 'P0001';
    end if;
  end loop;
  if v_crop is not null then
    if jsonb_typeof(v_farm -> 'crops') = 'array' then
      for e in select c.value from jsonb_array_elements(v_farm -> 'crops') c loop
        if jsonb_typeof(e) = 'object' and e ->> 'id' = v_crop then
          v_found := true;
          exit;
        end if;
      end loop;
    end if;
    if not v_found then
      raise exception 'showcase_not_owned' using errcode = 'P0001';
    end if;
  end if;
  -- 새로 보낸 테두리만 가졌는지 봄 (보내지 않아 그대로 둔 테두리는 예전 앱이 다른 것을 저장할 때 막지 않게)
  if p_frame is not null and v_frame is not null and not private.farm_has_frame(v_farm, v_frame) then
    raise exception 'showcase_not_owned' using errcode = 'P0001';
  end if;

  insert into public.showcase as s (user_id, crop, animals, frame, updated_at)
  values (me, v_crop, v_animals, v_frame, now())
  on conflict (user_id) do update
    set crop = excluded.crop, animals = excluded.animals, frame = excluded.frame, updated_at = excluded.updated_at;
  return jsonb_build_object('crop', v_crop, 'animals', to_jsonb(v_animals), 'frame', v_frame);
end
$$;

create or replace function public.my_showcase()
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
declare
  me uuid := auth.uid();
  sc public.showcase;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  select * into sc from public.showcase s where s.user_id = me;
  if not found then
    return jsonb_build_object('crop', null, 'animals', '[]'::jsonb, 'frame', null);
  end if;
  return jsonb_build_object('crop', sc.crop, 'animals', to_jsonb(sc.animals), 'frame', sc.frame);
end
$$;

revoke all on function public.set_showcase(text, text[], text) from public, anon, authenticated;
grant execute on function public.set_showcase(text, text[], text) to authenticated;

-- ---------------------------------------------------------------------------
-- 4. friend_farm: 고른 테두리 칸 (20270101000020_friend_card.sql 의 것을 대신함, 그 밖에는 그대로)
-- ---------------------------------------------------------------------------
create or replace function public.friend_farm(other uuid)
returns jsonb
language plpgsql stable security definer set search_path = ''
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
