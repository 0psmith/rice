-- 친구 농장 보기 = 친구의 '내 농장' 카드 (이슈 #210). public.friend_farm 이 마이페이지 내 농장 카드에 필요한 값을 더 돌려줍니다.
-- 앞 정의(20261231000002_prestige.sql)를 그대로 옮기고 아래만 바꿉니다.
--
-- 더하는 칸 (앱의 view/mypage.py 의 stat_rows 와 같은 뜻):
-- - keys_all, clicks_all: 평생 센 키 입력·클릭 (stats 의 칸, 20261215000000_counts.sql). 예전에는 '아직 화면에 안 보임' 이라
--   뺐는데(공개를 막는 결정은 없었음), 이제 친구에게 보입니다 (주인 확인 2026-12-12).
-- - crop_count: 서버 기록(saves.farm) 의 작물 수 (crops 배열에서 id 가 글자인 객체, 같은 id 는 한 번).
-- - skin_count, effect_count: 서버 기록의 skins·effects 배열에서 글자인 것의 수 (같은 것은 한 번).
--   서버 기록이 없거나 모양이 다르면 0.
-- 이미 있는 칸: animal_count(가진 동물 종류 수), skin(고른 스킨 = 카드 배경), animals·showcase(대표), level.
-- 총 코인·보석은 카드에서 빠졌으므로(#220) 더하지 않습니다.
-- 계속 빼는 칸: day_start·day_base·day_allow (매크로 하루 기준 숫자는 숨김).
-- 예전 앱이 쓰는 칸은 그대로 둡니다: nickname, level, total, animal_count, animals, skin, flagged, flag_reason, updated_at,
-- showcase, prestige(예전 앱 호환, 20270101000000_full_reset.sql 참고: 초기화한 농장은 늘 0).
-- 권한은 create or replace 라 그대로입니다 (20261207000000_macro_guard.sql: authenticated 만).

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
                               'prestige', private.prestige_n(v_farm));
end
$$;
