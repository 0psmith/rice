-- 오락실 주간 보상 1~3등, 명예의 전당, 우편함 (이슈 #11)
-- 설계: docs/plans/2026-12-05-오락실-주간-보상-3등-명예의-전당-우편함.md (주인 결정 2026-12-05)
--
-- 1. 설정: weekly_bonus(1등, 그대로), weekly_bonus_2(2등, 기본 30), weekly_bonus_3(3등, 기본 15).
--    관리자가 바꾼 뒤 weekly_bonus >= weekly_bonus_2 >= weekly_bonus_3 가 아니면 'arcade_config_invalid'
--    (예전 앱은 받은 보상을 weekly_bonus 로 자르므로 2·3등이 1등보다 많으면 덜 받음).
-- 2. 정산: 등수(rank(), 동점이면 1·1·3)가 3 이하인 사람마다 그 등수의 보상. 보상이 0 이면 우편함 줄은 없음.
--    그때의 1~3등을 arcade_weeks.podium 에 남김 (뒤의 무효·의심·비공개로 지난 주 결과가 바뀌지 않게).
--    winner·top_score·bonus(1등)는 예전처럼 채움.
-- 3. arcade_board 에 last_podium(지난 주 podium, 지금 닉네임), ends_at(이번 주가 끝나는 때)을 더함. 예전 칸은 그대로.
-- 4. arcade_inbox 줄에 rank. 새 arcade_mailbox(): 받은 것도 포함한 최근 30개 (앱이 직접 받기, 받은 것도 보여 줌).
--    예전 앱은 arcade_inbox 로 계속 자동으로 받음.

-- ---------------------------------------------------------------------------
-- 설정
-- ---------------------------------------------------------------------------
create or replace function private.arcade_spec()
returns table (k text, lo numeric, hi numeric, dflt numeric, whole boolean)
language sql immutable set search_path = ''
as $$
  values ('gem_score'::text, 1::numeric, 1000000::numeric, 500::numeric, true),
         ('daily_cap', 0, 1000, 30, true),
         ('weekly_bonus', 0, 10000, 50, true),          -- 1등
         ('weekly_bonus_2', 0, 10000, 30, true),        -- 2등
         ('weekly_bonus_3', 0, 10000, 15, true),        -- 3등
         ('min_seconds', 0, 600, 10, true)
$$;

-- 있던 설정에는 2·3등 칸이 없어 기본값(30, 15)이 붙음: 1등 보상이 그보다 작거나 0(주간 보상 끔)이면 순서가 깨지므로
-- 2등 = least(30, 1등), 3등 = least(15, 2등) 으로 적어 둠 (이미 칸이 있으면 그 값도 순서에 맞춤)
update public.app_config c
   set value = (cfg || jsonb_build_object('weekly_bonus_2', b2, 'weekly_bonus_3', least((cfg ->> 'weekly_bonus_3')::int, b2)))::text,
       updated_at = now()
  from (select private.arcade_cfg() as cfg) s
       cross join lateral (select least((s.cfg ->> 'weekly_bonus_2')::int, (s.cfg ->> 'weekly_bonus')::int) as b2) x
 where c.key = 'arcade';

-- 등수의 보상 (1~3 밖이면 0). 저장된 값이 순서를 어겨도 윗 등수보다 많이 주지 않음 (예전 앱은 1등 보상으로 자름)
create function private.arcade_prize(p_rank bigint)
returns int
language sql stable set search_path = ''
as $$
  select case p_rank when 1 then b1
                     when 2 then least(b2, b1)
                     when 3 then least(b3, b2, b1)
                     else 0 end
    from (select (c ->> 'weekly_bonus')::int as b1, (c ->> 'weekly_bonus_2')::int as b2, (c ->> 'weekly_bonus_3')::int as b3
            from (select private.arcade_cfg() as c) t) s
$$;

-- ---------------------------------------------------------------------------
-- 표
-- ---------------------------------------------------------------------------
alter table public.arcade_inbox add column rank smallint not null default 1 check (rank between 1 and 3);
alter table public.arcade_weeks add column podium jsonb;       -- [{rank, user_id, score, gems}] 정산 때 1~3등

-- 예전 정산 줄: 그 주 우편함 줄(1등)로 채움. 우편이 없으면(보상 0) winner 로
update public.arcade_weeks k set podium = coalesce(
  (select jsonb_agg(jsonb_build_object('rank', 1, 'user_id', i.user_id, 'score', k.top_score, 'gems', i.gems) order by i.id)
     from public.arcade_inbox i where i.game = k.game and i.week = k.week),
  case when k.winner is not null
       then jsonb_build_array(jsonb_build_object('rank', 1, 'user_id', k.winner, 'score', k.top_score, 'gems', 0))
       else '[]'::jsonb end);

-- ---------------------------------------------------------------------------
-- 정산 (끝난 주, 한 번만): 1~3등
-- ---------------------------------------------------------------------------
create or replace function private.arcade_settle(p_game text)
returns void
language plpgsql security definer set search_path = ''
as $$
declare
  cur   date := private.arcade_week(0);
  w     date;
  got   date;
  top   int;
  win   uuid;
  pod   jsonb;
begin
  -- 가장 늦게 정산한 주보다 뒤의 주만 봄 (20261216 과 같음)
  for w in select distinct r.week from public.arcade_runs r
            where r.game = p_game and r.status = 'done' and r.week < cur
              and r.week > coalesce((select max(k.week) from public.arcade_weeks k where k.game = p_game), '-infinity'::date)
            order by 1 loop
    got := null;
    insert into public.arcade_weeks (game, week) values (p_game, w)
      on conflict do nothing
      returning week into got;
    continue when got is null;                         -- 다른 요청이 정산함
    select x.best, x.user_id into top, win
      from private.arcade_ranked(p_game, w) x order by x.best desc, x.at, x.user_id limit 1;
    select coalesce(jsonb_agg(jsonb_build_object('rank', x.rank, 'user_id', x.user_id, 'score', x.best,
                                                 'gems', private.arcade_prize(x.rank))
                              order by x.best desc, x.at, x.user_id), '[]'::jsonb)
      into pod
      from private.arcade_ranked(p_game, w) x where x.rank <= 3;
    update public.arcade_weeks k set top_score = top, winner = win, bonus = private.arcade_prize(1), podium = pod
     where k.game = p_game and k.week = w;
    insert into public.arcade_inbox (user_id, game, week, gems, rank)
    select (e ->> 'user_id')::uuid, p_game, w, (e ->> 'gems')::int, (e ->> 'rank')::smallint
      from jsonb_array_elements(pod) e
     where (e ->> 'gems')::int > 0
        on conflict (user_id, game, week) do nothing;
  end loop;
end
$$;

-- ---------------------------------------------------------------------------
-- 읽기 (로그인한 사람)
-- ---------------------------------------------------------------------------
-- 이번 주 순위 → {week, top, me, last (20261216 과 같음),
--   last_podium: [{rank, nickname, score, gems}] 지난 주 정산 때의 1~3등 (탈퇴한 사람은 뺌),
--   ends_at: 이번 주가 끝나는 때 (다음 월요일 0시 한국 시각)}
create or replace function public.arcade_board(p_game text)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  me   uuid := auth.uid();
  cur  date := private.arcade_week(0);
  best int;
  rk   bigint;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if not private.arcade_known(p_game) then
    raise exception 'arcade_game_invalid' using errcode = 'P0001';
  end if;
  perform private.arcade_settle(p_game);
  select max(r.score) into best from public.arcade_runs r
   where r.user_id = me and r.game = p_game and r.week = cur and r.status = 'done';
  select x.rank into rk from private.arcade_ranked(p_game, cur) x where x.user_id = me;
  return jsonb_build_object(
    'week', cur,
    'top', coalesce((select jsonb_agg(jsonb_build_object('rank', t.rank, 'nickname', p.nickname, 'score', t.best, 'at', t.at)
                                      order by t.best desc, t.at, t.user_id)
                       from (select * from private.arcade_ranked(p_game, cur) x
                              order by x.best desc, x.at, x.user_id limit 50) t
                       join public.profiles p on p.user_id = t.user_id), '[]'::jsonb),
    'me', case when best is null then null else jsonb_build_object('best', best, 'rank', rk) end,
    'last', (select jsonb_build_object('nickname', p.nickname, 'score', k.top_score)
               from public.arcade_weeks k join public.profiles p on p.user_id = k.winner
              where k.game = p_game and k.week = private.arcade_week(1)),
    'last_podium', coalesce((select jsonb_agg(jsonb_build_object('rank', (e.v ->> 'rank')::int, 'nickname', p.nickname,
                                                                 'score', (e.v ->> 'score')::int, 'gems', (e.v ->> 'gems')::int)
                                              order by e.n)
                               from public.arcade_weeks k
                                    cross join lateral jsonb_array_elements(coalesce(k.podium, '[]'::jsonb)) with ordinality as e(v, n)
                                    join public.profiles p on p.user_id = (e.v ->> 'user_id')::uuid
                              where k.game = p_game and k.week = private.arcade_week(1)), '[]'::jsonb),
    'ends_at', ((cur + 7)::timestamp at time zone 'Asia/Seoul'));
end
$$;

-- 받지 않은 보상 → [{id, game, week, gems, rank}]. 모든 게임의 끝난 주를 먼저 정산함 (예전 앱이 자동으로 받는 길)
create or replace function public.arcade_inbox()
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  me uuid := auth.uid();
  g  text;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  for g in select distinct s.game from private.arcade_game_spec() s order by 1 loop
    perform private.arcade_settle(g);
  end loop;
  return coalesce((select jsonb_agg(jsonb_build_object('id', i.id, 'game', i.game, 'week', i.week, 'gems', i.gems,
                                                       'rank', i.rank)
                                    order by i.id)
                     from public.arcade_inbox i where i.user_id = me and i.claimed_at is null), '[]'::jsonb);
end
$$;

-- 우편함 → 받은 것도 포함한 최근 30개 [{id, game, week, rank, gems, claimed_at}] (id 내림차순). 먼저 정산함.
create function public.arcade_mailbox()
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  me uuid := auth.uid();
  g  text;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  for g in select distinct s.game from private.arcade_game_spec() s order by 1 loop
    perform private.arcade_settle(g);
  end loop;
  return coalesce((select jsonb_agg(jsonb_build_object('id', t.id, 'game', t.game, 'week', t.week, 'rank', t.rank,
                                                       'gems', t.gems, 'claimed_at', t.claimed_at)
                                    order by t.id desc)
                     from (select * from public.arcade_inbox i where i.user_id = me
                            order by i.id desc limit 30) t), '[]'::jsonb);
end
$$;

-- ---------------------------------------------------------------------------
-- 관리: 설정 바꾸기 (20261216 과 같고, 마지막에 보상 순서 검사)
-- ---------------------------------------------------------------------------
create or replace function public.admin_arcade_config(p_config jsonb)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  cur jsonb;
  ck  text;
  gk  text;
  sk  text;
  s   record;
  v   numeric;
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  if p_config is null or jsonb_typeof(p_config) <> 'object' then
    raise exception 'arcade_config_invalid' using errcode = 'P0001';
  end if;
  perform 1 from public.app_config c where c.key = 'arcade' for update;   -- 두 관리자가 동시에 바꿀 때 하나씩
  cur := private.arcade_cfg();
  for ck in select jsonb_object_keys(p_config) loop
    if ck = 'games' then
      if jsonb_typeof(p_config -> 'games') <> 'object' then
        raise exception 'arcade_config_invalid' using errcode = 'P0001';
      end if;
      for gk in select jsonb_object_keys(p_config -> 'games') loop
        if not private.arcade_known(gk) or jsonb_typeof(p_config -> 'games' -> gk) <> 'object' then
          raise exception 'arcade_config_invalid' using errcode = 'P0001';
        end if;
        for sk in select jsonb_object_keys(p_config -> 'games' -> gk) loop
          select * into s from private.arcade_game_spec() x where x.game = gk and x.k = sk;
          v := case when found then private.arcade_num(p_config -> 'games' -> gk -> sk, s.lo, s.hi, s.whole) end;
          if v is null then
            raise exception 'arcade_config_invalid' using errcode = 'P0001';
          end if;
          cur := jsonb_set(cur, array['games', gk, sk], to_jsonb(trim_scale(round(v, 2))));
        end loop;
      end loop;
    else
      select * into s from private.arcade_spec() x where x.k = ck;
      v := case when found then private.arcade_num(p_config -> ck, s.lo, s.hi, s.whole) end;
      if v is null then
        raise exception 'arcade_config_invalid' using errcode = 'P0001';
      end if;
      cur := cur || jsonb_build_object(ck, v);
    end if;
  end loop;
  cur := private.arcade_clean(cur);
  if (cur ->> 'weekly_bonus')::int < (cur ->> 'weekly_bonus_2')::int
     or (cur ->> 'weekly_bonus_2')::int < (cur ->> 'weekly_bonus_3')::int then   -- 1등 >= 2등 >= 3등
    raise exception 'arcade_config_invalid' using errcode = 'P0001';
  end if;
  if char_length(cur::text) > 4096 then                                    -- app_config 'arcade' 값 길이 한도
    raise exception 'arcade_config_invalid' using errcode = 'P0001';
  end if;
  insert into public.app_config (key, value, updated_at) values ('arcade', cur::text, now())
    on conflict (key) do update set value = excluded.value, updated_at = excluded.updated_at;
  perform private.admin_note('arcade_config', cur);
  return cur;
end
$$;

-- ---------------------------------------------------------------------------
-- 실행 권한 (create or replace 한 함수는 권한이 그대로 남음)
-- ---------------------------------------------------------------------------
revoke all on function private.arcade_prize(bigint) from public, anon, authenticated;
revoke all on function public.arcade_mailbox() from public, anon, authenticated;
grant execute on function public.arcade_mailbox() to authenticated;
