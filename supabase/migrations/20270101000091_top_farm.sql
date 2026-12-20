-- 순위 1~5위 농장은 친구가 아니어도 보기 (이슈 #286)
--
-- 1. private.in_top_ranks(p_user, p_n): 그 사람이 지금 전체 순위 p_n 위 안에 있는지. 보는 순위는 순위 창의 전체(global) 순위 넷:
--    - 누적: public.leaderboard('global') 와 같은 조건·순서 (전체 순위 공개 public_rank, 의심 표시 flagged 제외,
--      레벨 desc · 총 입력 desc 의 rank())
--    - 오늘·이번 주·이번 달(back 0): public.period_leaderboard('global', 기간, 0) 과 같은 조건·순서 (그 기간 stats_daily 합이 0 보다 큼,
--      public_rank, flagged 제외, 친 수 desc 의 rank())
--    rank() 라 같은 순위가 겹치면 화면에 5위로 보이는 사람은 모두 들어갑니다 (화면 순위 숫자와 같음).
--    leaderboard / period_leaderboard 는 상위 n 줄만 잘라 돌려주지만 rank 는 자르기 전에 매기므로, 여기서도 자르지 않고 같은 rank 를 씁니다.
-- 2. public.friend_farm(other): 앞 정의 20270101000040_quest_items.sql 그대로 (돌려주는 칸 모두 같음). 친구 검사만
--    '친구이거나, in_top_ranks(other, 5)' 면 허용으로 바꿈. 둘 다 아니면 예전처럼 not_friend.
--    1회성 도전과제 '친구농장 구경해보기'(quest_marks 'friend_visit')는 친구 농장을 봤을 때만 남깁니다 (과제 뜻이 친구 농장 구경.
--    상위 농장만 구경해도 받게 되면 친구를 사귀게 하려는 과제가 아니게 됨). 자기 농장도 예전처럼 세지 않습니다.
--
-- 개인정보: 전체 순위 공개를 켠(public_rank) 사람 중 지금 1~5위의 농장 카드(평생 타자·클릭, 작물·동물·스킨·효과 수,
-- 대표 작물·동물, 테두리)를 로그인한 누구나 볼 수 있게 됩니다. 순위 공개를 끈 사람·의심 표시가 있는 사람은 순위에 없으므로 그대로 친구만.
-- 예전 앱은 순위 창에서 친구 줄만 누르므로 바뀌는 것이 없습니다.

create function private.in_top_ranks(p_user uuid, p_n int)
returns boolean
language plpgsql stable security definer set search_path = ''
as $$
declare
  per text;
  f   date;
  t   date;
begin
  if p_user is null or coalesce(p_n, 0) < 1 then
    return false;
  end if;
  -- 전체 순위에 아예 안 나오는 사람(순위 공개를 끔, 의심 표시)은 바로 거짓 (아래 순위 계산의 조건과 같음)
  if not exists (select 1 from public.profiles p where p.user_id = p_user and p.public_rank)
     or coalesce((select s.flagged from public.stats s where s.user_id = p_user), false) then
    return false;
  end if;
  -- 누적 전체 순위 (public.leaderboard 'global')
  if exists (
    select 1
      from (select s.user_id as uid, rank() over (order by s.level desc, s.total desc) as rk
              from public.stats s
              join public.profiles p on p.user_id = s.user_id
             where p.public_rank and not s.flagged) q
     where q.uid = p_user and q.rk <= p_n
  ) then
    return true;
  end if;
  -- 오늘·이번 주·이번 달 전체 순위 (public.period_leaderboard 'global', back 0)
  foreach per in array array['day', 'week', 'month'] loop
    select r.d_from, r.d_to into f, t from private.period_range(per, 0) r;
    if exists (
      with sums as (
        select d.user_id, sum(d.presses)::bigint as presses
          from public.stats_daily d
         where d.day >= f and d.day < t
         group by d.user_id
        having sum(d.presses) > 0
      )
      select 1
        from (select x.user_id as uid, rank() over (order by x.presses desc) as rk
                from sums x
                join public.profiles p on p.user_id = x.user_id
                left join public.stats s on s.user_id = x.user_id
               where p.public_rank and not coalesce(s.flagged, false)) q
       where q.uid = p_user and q.rk <= p_n
    ) then
      return true;
    end if;
  end loop;
  return false;
end
$$;

revoke all on function private.in_top_ranks(uuid, int) from public, anon, authenticated;

-- 친구 또는 상위 1~5위 농장 보기 (앞 정의 20270101000040_quest_items.sql 그대로, 친구 검사와 표시 조건만 바꿈.
-- create or replace 라 실행 권한은 예전 그대로: 로그인한 사용자만)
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
  v_friend boolean := false;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if other is distinct from me then
    v_friend := private.are_friends(me, other);
    -- 친구가 아니어도 지금 전체 순위(누적·오늘·이번 주·이번 달) 1~5위면 볼 수 있음 (이슈 #286). 아니면 예전처럼 not_friend
    if not v_friend and not private.in_top_ranks(other, 5) then
      raise exception 'not_friend' using errcode = 'P0001';
    end if;
  end if;
  if v_friend then                                  -- 1회성 도전과제 '친구농장 구경해보기' (이슈 #224): 친구 농장을 봤을 때만 (상위 농장 구경은 세지 않음)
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
