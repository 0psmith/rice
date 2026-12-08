-- 마이페이지 대표 작물·대표 동물 (이슈 #156). 앱의 마이페이지 '내 농장' 탭에서 고르고, 다른 사람 농장 보기(friend_farm)에 보입니다.
--
-- 대표 선택은 서버에만 둡니다 (농장 기록에 칸을 더하지 않음: 예전 앱의 clean_farm 이 모르는 칸을 지우고, 같이 치는 기기도 고를 수 있게).
-- - 표 showcase: 한 사람당 한 줄. crop = 대표 작물 이름(농장 crops[].id, 없으면 null), animals = 대표 동물 id 최대 5개 (고른 순서).
--   RLS 를 켜고 직접 읽고 쓰는 권한은 주지 않습니다 (아래 RPC 로만).
-- - set_showcase(p_crop, p_animals) -> {"crop", "animals"}: 내 대표 저장. 둘 다 비우면 줄을 지움(대표를 정하지 않은 사람).
--   오류: not_logged_in, no_profile(닉네임 없음), showcase_invalid(모양: 동물 6개 이상·같은 id 두 번·id 모양·작물 이름 길이),
--   showcase_not_owned(내 서버 기록(saves.farm)에 없는 작물·동물, 서버 기록이 없으면 무엇이든).
--   작물이 '최고 레벨'인지는 앱만 봅니다: 서버는 작물 레벨표(앱 내장 표 + 서버 콘텐츠)를 모르므로 '가진 작물인지'까지만 확인합니다.
-- - my_showcase() -> {"crop", "animals"}: 내가 저장한 대표 (정하지 않았으면 crop null, animals []).
-- - friend_farm(other) 바꾸기 (20261215000000_counts.sql 의 것을 대신함, 시그니처·예전 칸은 그대로):
--   - animals: 보여 줄 동물 최대 5마리. 대표 동물을 정했으면 그중 지금도 가진 것(고른 순서), 아니면(또는 다 없어졌으면)
--     지금 가진 동물(stats.animals, id 순) 앞 5마리. 예전 앱도 이 칸을 그대로 그리므로 친구 농장 보기의 동물이 5마리로 줄어듭니다
--     (하위 업무 "친구 농장 보기에서 뜨는 동물 수 조정"). 가진 동물 수는 animal_count 그대로.
--   - showcase (새 칸): 대표를 정한 사람이면 {"crop": 지금도 가진 대표 작물 또는 null, "crop_level": 그 작물 레벨 또는 null,
--     "animals": 지금도 가진 대표 동물}, 정하지 않았으면 null. 예전 앱은 모르는 칸이라 읽지 않습니다.
-- 예전 앱은 그대로 씁니다: 새 함수는 부르지 않고, friend_farm 은 같은 모양에 칸 하나가 늘고 동물 목록이 짧아질 뿐입니다.

-- ---------------------------------------------------------------------------
-- 표
-- ---------------------------------------------------------------------------
create table public.showcase (
  user_id    uuid primary key references auth.users (id) on delete cascade,
  crop       text,
  animals    text[] not null default '{}',
  updated_at timestamptz not null default now(),
  constraint showcase_crop_shape check (crop is null or (char_length(crop) between 1 and 40 and btrim(crop) <> '')),
  constraint showcase_animals_count check (cardinality(animals) <= 5)
);
alter table public.showcase enable row level security;
revoke all on public.showcase from anon, authenticated;
grant select, insert, update, delete on public.showcase to service_role;

-- ---------------------------------------------------------------------------
-- 내 대표 저장
-- ---------------------------------------------------------------------------
create function public.set_showcase(p_crop text default null, p_animals text[] default '{}')
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  me        uuid := auth.uid();
  v_crop    text := nullif(p_crop, '');
  v_animals text[] := coalesce(p_animals, '{}');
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
  -- 모양: 동물은 1차원 5개까지, 같은 id 두 번 없음, id 모양(펫 id 와 같음). 작물 이름은 1~40자, 공백만은 안 됨
  if coalesce(array_ndims(v_animals), 1) <> 1 or cardinality(v_animals) > 5
     or (select count(distinct x) from unnest(v_animals) x) <> cardinality(v_animals)
     or exists (select 1 from unnest(v_animals) x where x is null or x !~ '^[a-z0-9_]{1,32}$')
     or (v_crop is not null and (char_length(v_crop) > 40 or btrim(v_crop) = '')) then
    raise exception 'showcase_invalid' using errcode = 'P0001';
  end if;

  if v_crop is null and cardinality(v_animals) = 0 then         -- 대표를 비움: 정하지 않은 사람으로
    delete from public.showcase s where s.user_id = me;
    return jsonb_build_object('crop', null, 'animals', '[]'::jsonb);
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

  insert into public.showcase as s (user_id, crop, animals, updated_at)
  values (me, v_crop, v_animals, now())
  on conflict (user_id) do update set crop = excluded.crop, animals = excluded.animals, updated_at = excluded.updated_at;
  return jsonb_build_object('crop', v_crop, 'animals', to_jsonb(v_animals));
end
$$;

-- ---------------------------------------------------------------------------
-- 내가 저장한 대표
-- ---------------------------------------------------------------------------
create function public.my_showcase()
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
    return jsonb_build_object('crop', null, 'animals', '[]'::jsonb);
  end if;
  return jsonb_build_object('crop', sc.crop, 'animals', to_jsonb(sc.animals));
end
$$;

-- ---------------------------------------------------------------------------
-- friend_farm 바꾸기 (20261215000000_counts.sql 의 것을 대신함): 동물은 대표(또는 앞) 5마리까지, 대표 칸 showcase 를 더함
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
  v_farm   jsonb;
  e        jsonb;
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
  select * into sc from public.showcase x where x.user_id = other;
  has_sc := found;
  if has_sc then
    -- 대표 동물 중 지금도 가진 것 (고른 순서)
    select coalesce(array_agg(t.a order by t.i), '{}') into v_pick
      from unnest(sc.animals) with ordinality t(a, i)
     where t.a = any (v_owned);
    -- 대표 작물: 지금도 서버 기록에 있을 때만, 레벨도 같이
    if sc.crop is not null then
      select s.farm into v_farm from public.saves s where s.user_id = other;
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
  return (to_jsonb(st) - 'day_start' - 'day_base' - 'day_allow' - 'keys_all' - 'clicks_all')
         || jsonb_build_object('animals', to_jsonb(coalesce(v_show, '{}')),
                               'showcase', case when has_sc
                                                then jsonb_build_object('crop', v_crop, 'crop_level', v_level,
                                                                        'animals', to_jsonb(v_pick))
                                           end);
end
$$;

-- ---------------------------------------------------------------------------
-- 실행 권한 (create or replace 한 friend_farm 은 예전 권한 그대로)
-- ---------------------------------------------------------------------------
revoke all on function public.set_showcase(text, text[]), public.my_showcase() from public, anon, authenticated;
grant execute on function public.set_showcase(text, text[]), public.my_showcase() to authenticated;
