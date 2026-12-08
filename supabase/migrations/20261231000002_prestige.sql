-- 프레스티지 회차 표시 (이슈 #192, 설계 docs/plans/2026-12-08-프레스티지.md). 친구 농장 카드·순위 줄에 '3회차'를 보이려고
-- friend_farm, leaderboard, period_leaderboard 가 그 사람 서버 기록(saves.farm)의 prestige.n 을 같이 돌려줍니다.
--
-- - private.prestige_n(farm jsonb) -> int: farm -> 'prestige' -> 'n' 이 0~10,000 의 정수(JSON 숫자)일 때만 그 값, 아니면 0.
--   앱(core/farm.py 의 PRESTIGE_N_MAX)과 같은 범위입니다. 서버 기록이 없으면(null) 0.
-- - friend_farm(other) 바꾸기 (20261230000000_showcase.sql 의 것을 대신함, 시그니처·예전 칸은 그대로): 결과 jsonb 에 'prestige'(int) 칸을 더함.
-- - leaderboard(scope, lim) / period_leaderboard(scope, period, back, lim): 돌려주는 표 끝에 prestige int 열을 더함.
--   돌려주는 모양이 바뀌므로 drop 하고 다시 만들고, 실행 권한도 예전처럼(로그인한 사용자만) 다시 줍니다.
--   순위 계산·거르기·정렬·한도는 예전(20261204000000_init.sql, 20261208000000_period_stats.sql)과 같고, 고른 줄(lim 까지)에만
--   saves 를 붙여 읽습니다.
-- 예전 앱은 모르는 칸·열이라 읽지 않습니다 (PC net/social.py·웹 net/social.ts 모두 줄을 dict 그대로 받음).

-- ---------------------------------------------------------------------------
-- 회차 읽기
-- ---------------------------------------------------------------------------
create function private.prestige_n(farm jsonb)
returns int
language plpgsql immutable set search_path = ''
as $$
declare
  v jsonb := farm -> 'prestige' -> 'n';
begin
  if v is null or jsonb_typeof(v) <> 'number' then
    return 0;
  end if;
  if (v #>> '{}')::numeric between 0 and 10000 and (v #>> '{}')::numeric = trunc((v #>> '{}')::numeric) then
    return (v #>> '{}')::numeric::int;
  end if;
  return 0;
end
$$;

revoke all on function private.prestige_n(jsonb) from public, anon, authenticated;

-- ---------------------------------------------------------------------------
-- friend_farm: 20261230000000_showcase.sql 그대로에 'prestige' 칸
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
  select s.farm into v_farm from public.saves s where s.user_id = other;     -- 회차·대표 작물 레벨을 읽을 서버 기록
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
  return (to_jsonb(st) - 'day_start' - 'day_base' - 'day_allow' - 'keys_all' - 'clicks_all')
         || jsonb_build_object('animals', to_jsonb(coalesce(v_show, '{}')),
                               'showcase', case when has_sc
                                                then jsonb_build_object('crop', v_crop, 'crop_level', v_level,
                                                                        'animals', to_jsonb(v_pick))
                                           end,
                               'prestige', private.prestige_n(v_farm));
end
$$;

-- ---------------------------------------------------------------------------
-- leaderboard: 20261204000000_init.sql 그대로에 prestige 열
-- ---------------------------------------------------------------------------
drop function public.leaderboard(text, int);

-- 순위표. scope 'global' = 전체 순위 공개를 켠 사람(치트 표시 제외), 'friends' = 나와 수락된 친구.
-- 레벨, 총 입력 순. 같은 레벨·같은 입력이면 같은 순위(rank). prestige = 회차 (서버 기록의 prestige.n, 이상하면 0)
create function public.leaderboard(scope text, lim int default 50)
returns table (rank bigint, user_id uuid, nickname text, level int, total bigint, animal_count int, skin text,
               prestige int)
language plpgsql stable security definer set search_path = ''
as $$
#variable_conflict use_column
declare
  me uuid := auth.uid();
  n  int := least(greatest(coalesce(lim, 50), 1), 100);
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if scope = 'global' then
    return query
      select q.rk, q.uid, q.nick, q.lv, q.tot, q.ac, q.sk, private.prestige_n(sv.farm)
        from (select rank() over (order by s.level desc, s.total desc) as rk, s.user_id as uid, p.nickname as nick,
                     s.level as lv, s.total as tot, s.animal_count as ac, s.skin as sk
                from public.stats s
                join public.profiles p on p.user_id = s.user_id
               where p.public_rank and not s.flagged
               order by s.level desc, s.total desc, lower(p.nickname)
               limit n) q
        left join public.saves sv on sv.user_id = q.uid
       order by q.lv desc, q.tot desc, lower(q.nick);
  elsif scope = 'friends' then
    return query
      select q.rk, q.uid, q.nick, q.lv, q.tot, q.ac, q.sk, private.prestige_n(sv.farm)
        from (select rank() over (order by s.level desc, s.total desc) as rk, s.user_id as uid, p.nickname as nick,
                     s.level as lv, s.total as tot, s.animal_count as ac, s.skin as sk
                from public.stats s
                join public.profiles p on p.user_id = s.user_id
               where s.user_id = me or private.are_friends(me, s.user_id)
               order by s.level desc, s.total desc, lower(p.nickname)
               limit n) q
        left join public.saves sv on sv.user_id = q.uid
       order by q.lv desc, q.tot desc, lower(q.nick);
  else
    raise exception 'scope_invalid' using errcode = 'P0001';
  end if;
end
$$;

-- ---------------------------------------------------------------------------
-- period_leaderboard: 20261208000000_period_stats.sql 그대로에 prestige 열
-- (기간 계산 private.period_range 는 20261211000000_admin.sql 의 것: 'season' 포함)
-- ---------------------------------------------------------------------------
drop function public.period_leaderboard(text, text, int, int);

-- 기간 순위. scope 'global' (전체 순위 공개를 켠 사람, 매크로 의심 제외) / 'friends' (나와 수락된 친구).
-- period 'day' / 'week' / 'month' / 'season', back 0 = 이번, 1 = 지난번. 그 기간에 친 수(presses) 순, 0 인 사람은 빠짐.
-- prestige = 회차 (서버 기록의 prestige.n, 이상하면 0)
create function public.period_leaderboard(scope text, period text, back int default 0, lim int default 50)
returns table (rank bigint, user_id uuid, nickname text, presses bigint, level int, animal_count int, skin text,
               d_from date, d_to date, prestige int)
language plpgsql stable security definer set search_path = ''
as $$
#variable_conflict use_column
declare
  me uuid := auth.uid();
  n  int := least(greatest(coalesce(lim, 50), 1), 100);
  f  date;
  t  date;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if scope is null or scope not in ('global', 'friends') then
    raise exception 'scope_invalid' using errcode = 'P0001';
  end if;
  select r.d_from, r.d_to into f, t from private.period_range(period, back) r;
  return query
    with sums as (
      select d.user_id, sum(d.presses)::bigint as presses
        from public.stats_daily d
       where d.day >= f and d.day < t
       group by d.user_id
      having sum(d.presses) > 0
    ), top as (
      select rank() over (order by x.presses desc) as rk, x.user_id as uid, p.nickname as nick, x.presses as pr,
             s.level as lv, s.animal_count as ac, s.skin as sk
        from sums x
        join public.profiles p on p.user_id = x.user_id
        left join public.stats s on s.user_id = x.user_id
       where (scope = 'global' and p.public_rank and not coalesce(s.flagged, false))
          or (scope = 'friends' and (x.user_id = me or private.are_friends(me, x.user_id)))
       order by x.presses desc, lower(p.nickname)
       limit n
    )
    select q.rk, q.uid, q.nick, q.pr, q.lv, q.ac, q.sk, f, t, private.prestige_n(sv.farm)
      from top q
      left join public.saves sv on sv.user_id = q.uid
     order by q.pr desc, lower(q.nick);
end
$$;

-- ---------------------------------------------------------------------------
-- 함수 실행 권한 (다시 만든 두 순위 함수는 예전처럼 로그인한 사용자만. create or replace 한 friend_farm 은 예전 권한 그대로)
-- ---------------------------------------------------------------------------
revoke all on function public.leaderboard(text, int), public.period_leaderboard(text, text, int, int)
  from public, anon, authenticated;
grant execute on function public.leaderboard(text, int), public.period_leaderboard(text, text, int, int) to authenticated;
