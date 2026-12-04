-- 미니게임 오락실: 판 시작·끝 확인, 보석 하루 상한, 게임마다 주간 순위, 지난 주 1등 우편함, 관리 RPC.
-- 설계: docs/plans/2026-12-04-미니게임-오락실.md 의 "보석과 하루 상한", "주간 순위와 1등 보상", "서버" (주인 결정 2026-12-04)
--
-- 1. 설정: app_config 'arcade' (JSON 글자, 이 키만 4096자까지). 누구나 arcade_config() 로 읽음(로그인 안 해도), 관리자만 admin_arcade_config 로 바꿈.
--    이상한 칸은 기본값. 정책 번호는 20261214000000_policy.sql 의 app_config 트리거가 값이 바뀔 때 올림 (따로 더할 것 없음).
-- 2. 판: arcade_start 가 서버 시각으로 판을 열고, arcade_finish 가 흐른 시간·점수 확인(private.arcade_check_<게임>)으로
--    done/rejected 를 정하고 보석을 정함. 보석 = min(floor(점수 / gem_score), daily_cap - 오늘 준 수), 흐른 시간이
--    min_seconds 보다 짧거나 rejected 면 0. 오늘 = 끝낸 때의 한국 시각 날짜. 2시간 지난 열린 판은 void (끝낼 수 없음).
-- 3. 주간 순위: 게임마다, 주(한국 시각 월요일 0시 시작, period_range('week', n))마다 한 사람의 한 판 최고 점수.
--    대상은 전체 순위 공개(profiles.public_rank), 매크로 의심 아님(stats.flagged), 농장에 dev 표시 없음(saves.farm.dev).
--    같은 점수는 같은 등수(rank), 먼저 낸 사람이 위. 판의 주는 끝낸 때의 주.
-- 4. 정산(크론 없음): arcade_board·arcade_inbox 를 부를 때 끝난 주 중 아직 정산하지 않은 주를 그때 정산.
--    arcade_weeks (game, week) 를 insert ... on conflict do nothing 으로 넣은 쪽만 우편함을 만듦 (동시에 읽어도 한 번).
--    1등(동점이면 모두)에게 weekly_bonus 보석. 대상 판단은 정산하는 때의 상태.
-- 표는 모두 RLS 를 켜고 정책을 두지 않음: 사용자는 RPC 로만 씀.

-- ---------------------------------------------------------------------------
-- 설정
-- ---------------------------------------------------------------------------
-- 모든 게임에 공통인 칸: 이름, 가장 작은 값, 가장 큰 값, 기본값, 정수만인지
create function private.arcade_spec()
returns table (k text, lo numeric, hi numeric, dflt numeric, whole boolean)
language sql immutable set search_path = ''
as $$
  values ('gem_score'::text, 1::numeric, 1000000::numeric, 500::numeric, true),
         ('daily_cap', 0, 1000, 30, true),
         ('weekly_bonus', 0, 10000, 50, true),
         ('min_seconds', 0, 600, 10, true)
$$;

-- 게임마다의 칸. 여기에 있는 게임이 '아는 게임'이고, 게임마다 private.arcade_check_<게임> 함수가 있어야 함.
create function private.arcade_game_spec()
returns table (game text, k text, lo numeric, hi numeric, dflt numeric, whole boolean)
language sql immutable set search_path = ''
as $$
  values ('word_rain'::text, 'max_lps'::text, 1::numeric, 100::numeric, 10::numeric, false),   -- 초당 최대 글자
         ('word_rain', 'stage_words', 1, 1000, 15, true)                                     -- 단계당 단어 수
$$;

create function private.arcade_known(p_game text)
returns boolean
language sql immutable set search_path = ''
as $$
  select p_game is not null and exists (select 1 from private.arcade_game_spec() g where g.game = p_game)
$$;

-- 한 칸의 값: 숫자이고 범위 안이고 (정수 칸이면) 정수면 그 값, 아니면 null.
-- plpgsql 로 둠: SQL 함수는 끼워 넣어져 상수 접기 때 글자를 숫자로 바꾸다 오류가 날 수 있음.
create function private.arcade_num(v jsonb, lo numeric, hi numeric, whole boolean)
returns numeric
language plpgsql immutable set search_path = ''
as $$
declare
  n numeric;
begin
  if jsonb_typeof(v) is distinct from 'number' then
    return null;
  end if;
  n := (v #>> '{}')::numeric;
  if n < lo or n > hi or (whole and n <> trunc(n)) then
    return null;
  end if;
  return trim_scale(n);
end
$$;

-- 모든 칸이 있는 설정. 없거나 이상한 칸은 기본값. raw 가 객체가 아니어도 됨.
create function private.arcade_clean(raw jsonb)
returns jsonb
language sql immutable set search_path = ''
as $$
  select (select jsonb_object_agg(s.k, to_jsonb(coalesce(private.arcade_num(raw -> s.k, s.lo, s.hi, s.whole), s.dflt)))
            from private.arcade_spec() s)
         || jsonb_build_object('games',
              (select jsonb_object_agg(g.game, g.cfg)
                 from (select gs.game,
                              jsonb_object_agg(gs.k, to_jsonb(coalesce(private.arcade_num(raw -> 'games' -> gs.game -> gs.k,
                                                                                     gs.lo, gs.hi, gs.whole), gs.dflt))) as cfg
                         from private.arcade_game_spec() gs
                        group by gs.game) g))
$$;

-- 지금 설정 (app_config 'arcade', 없거나 JSON 이 아니면 기본값)
create function private.arcade_cfg()
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
declare
  raw jsonb;
begin
  begin
    select c.value::jsonb into raw from public.app_config c where c.key = 'arcade';
  exception when others then
    raw := null;
  end;
  return private.arcade_clean(raw);
end
$$;

-- app_config 값 길이: 다른 키는 지금처럼 256자, 'arcade' 만 4096자 (게임이 늘어도 한 줄에 담기게).
-- 같은 표에 두므로 값이 바뀌면 20261214 의 app_config 트리거가 정책 번호를 그대로 올림.
alter table public.app_config drop constraint app_config_text_length;
alter table public.app_config add constraint app_config_text_length check (
  char_length(key) between 1 and 64
  and char_length(value) <= case when key = 'arcade' then 4096 else 256 end);

insert into public.app_config (key, value)
  values ('arcade', private.arcade_clean(null)::text)
  on conflict (key) do nothing;

-- 지금 설정 (누구나, 로그인 안 해도)
create function public.arcade_config()
returns jsonb
language sql stable security definer set search_path = ''
as $$
  select private.arcade_cfg()
$$;

-- ---------------------------------------------------------------------------
-- 표
-- ---------------------------------------------------------------------------
create table public.arcade_runs (
  id         bigint generated always as identity primary key,
  user_id    uuid not null references auth.users (id) on delete cascade,
  game       text not null check (char_length(game) between 1 and 32),
  started_at timestamptz not null default now(),
  ended_at   timestamptz,
  seconds    numeric(10, 1),                 -- 흐른 초 (끝낸 때 - 시작)
  score      int,
  counts     jsonb,                          -- 점수 확인용 횟수 (앱이 보낸 것)
  gems       int not null default 0,
  week       date not null,                  -- 한국 시각 주 시작일 (월요일). 끝내면 끝낸 때의 주
  status     text not null default 'open' check (status in ('open', 'done', 'rejected', 'void')),
  reason     text,                           -- rejected: letters/stage/score/counts, void: timeout/admin
  constraint arcade_runs_counts_size check (counts is null or pg_column_size(counts) <= 2048)
);
create index arcade_runs_board_idx on public.arcade_runs (game, week, status, score desc);
create index arcade_runs_user_idx on public.arcade_runs (user_id, started_at desc);
alter table public.arcade_runs enable row level security;
revoke all on public.arcade_runs from anon, authenticated;
grant select, insert, update, delete on public.arcade_runs to service_role;

-- 하루(한국 시각)에 준 보석 합 (모든 게임을 합침)
create table public.arcade_daily (
  user_id uuid not null references auth.users (id) on delete cascade,
  day     date not null,
  gems    int not null default 0 check (gems >= 0),
  primary key (user_id, day)
);
alter table public.arcade_daily enable row level security;
revoke all on public.arcade_daily from anon, authenticated;
grant select, insert, update, delete on public.arcade_daily to service_role;

-- 정산한 주. 1등 기록(같은 점수면 먼저 낸 사람)은 지난 주 1등 표시에 씀.
create table public.arcade_weeks (
  game       text not null,
  week       date not null,
  settled_at timestamptz not null default now(),
  top_score  int,
  winner     uuid references auth.users (id) on delete set null,
  bonus      int,
  primary key (game, week)
);
alter table public.arcade_weeks enable row level security;
revoke all on public.arcade_weeks from anon, authenticated;
grant select, insert, update, delete on public.arcade_weeks to service_role;

-- 1등 보상 우편함
create table public.arcade_inbox (
  id         bigint generated always as identity primary key,
  user_id    uuid not null references auth.users (id) on delete cascade,
  game       text not null,
  week       date not null,
  gems       int not null check (gems >= 0),
  created_at timestamptz not null default now(),
  claimed_at timestamptz,
  unique (user_id, game, week)
);
alter table public.arcade_inbox enable row level security;
revoke all on public.arcade_inbox from anon, authenticated;
grant select, insert, update, delete on public.arcade_inbox to service_role;

-- ---------------------------------------------------------------------------
-- 도우미
-- ---------------------------------------------------------------------------
create function private.arcade_week(back int)
returns date
language sql stable set search_path = ''
as $$
  select r.d_from from private.period_range('week', back) r
$$;

-- 순위에 오르는 사람 (전체 순위 공개, 매크로 의심 아님, 농장에 dev 표시 없음)
create function private.arcade_eligible(uid uuid)
returns boolean
language sql stable security definer set search_path = ''
as $$
  select coalesce((select p.public_rank from public.profiles p where p.user_id = uid), false)
         and not coalesce((select s.flagged from public.stats s where s.user_id = uid), false)
         and (select sv.farm ->> 'dev' from public.saves sv where sv.user_id = uid) is null
$$;

-- 그 주의 순위: 순위에 오르는 사람마다 done 판의 최고 점수와 그 점수를 처음 낸 때, 등수.
create function private.arcade_ranked(p_game text, p_week date)
returns table (user_id uuid, best int, at timestamptz, rank bigint)
language sql stable security definer set search_path = ''
as $$
  select b.user_id, b.score, b.ended_at, rank() over (order by b.score desc)
    from (select distinct on (r.user_id) r.user_id, r.score, r.ended_at
            from public.arcade_runs r
           where r.game = p_game and r.week = p_week and r.status = 'done'
           order by r.user_id, r.score desc, r.ended_at, r.id) b
   where private.arcade_eligible(b.user_id)
$$;

-- 0 이상 10^9 이하 정수면 그 값, 아니면 null
create function private.arcade_int(v jsonb)
returns bigint
language sql immutable set search_path = ''
as $$
  select private.arcade_num(v, 0, 1000000000, true)::bigint
$$;

-- ---------------------------------------------------------------------------
-- 점수 확인 (게임마다 하나: private.arcade_check_<게임>). 문제가 없으면 null, 있으면 이유.
-- ---------------------------------------------------------------------------
-- 단어 소나기: p_counts = {"words": 없앤 단어, "letters": 맞힌 글자, "stage": 마지막 단계}, p_cfg = 게임 설정
--   letters <= 흐른 초 x max_lps + 20, words <= letters                → 아니면 'letters'
--   1 <= stage <= 1 + floor(words / stage_words)                       → 아니면 'stage'
--   0 <= score <= letters x 10 x stage x 3 (황금 단어)                   → 아니면 'score'
--   횟수가 없거나 0 이상 정수가 아님                                       → 'counts'
create function private.arcade_check_word_rain(p_score int, p_counts jsonb, p_seconds numeric, p_cfg jsonb)
returns text
language plpgsql immutable set search_path = ''
as $$
declare
  words   bigint := private.arcade_int(p_counts -> 'words');
  letters bigint := private.arcade_int(p_counts -> 'letters');
  stage   bigint := private.arcade_int(p_counts -> 'stage');
  lps     numeric := coalesce((p_cfg ->> 'max_lps')::numeric, 10);
  per     numeric := greatest(coalesce((p_cfg ->> 'stage_words')::numeric, 15), 1);
begin
  if jsonb_typeof(p_counts) is distinct from 'object' or words is null or letters is null or stage is null then
    return 'counts';
  end if;
  if letters > greatest(coalesce(p_seconds, 0), 0) * lps + 20 or words > letters then
    return 'letters';
  end if;
  if stage < 1 or stage > 1 + floor(words / per) then
    return 'stage';
  end if;
  if p_score is null or p_score < 0 or p_score > letters * 10 * stage * 3 then
    return 'score';
  end if;
  return null;
end
$$;

-- ---------------------------------------------------------------------------
-- 정산 (끝난 주, 한 번만)
-- ---------------------------------------------------------------------------
create function private.arcade_settle(p_game text)
returns void
language plpgsql security definer set search_path = ''
as $$
declare
  cur   date := private.arcade_week(0);
  prize int := (private.arcade_cfg() ->> 'weekly_bonus')::int;
  w     date;
  got   date;
  top   int;
  win   uuid;
begin
  -- 가장 늦게 정산한 주보다 뒤의 주만 봄 (정산은 늘 오래된 주부터 한꺼번에 하므로, 그보다 앞의 주는 이미 끝남).
  -- 정산한 뒤에 그보다 앞의 주에 들어온 done 판(주 경계에서 늦게 커밋된 끝내기 등)은 정산하지 않음.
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
    update public.arcade_weeks k set top_score = top, winner = win, bonus = prize
     where k.game = p_game and k.week = w;
    if win is not null and prize > 0 then
      insert into public.arcade_inbox (user_id, game, week, gems)
      select x.user_id, p_game, w, prize from private.arcade_ranked(p_game, w) x where x.rank = 1
        on conflict (user_id, game, week) do nothing;
    end if;
  end loop;
end
$$;

-- ---------------------------------------------------------------------------
-- 판 (로그인한 사람)
-- ---------------------------------------------------------------------------
-- 판 시작 → {run_id, started_at}. 1시간 안에 20번 시작했으면 'arcade_busy'.
create function public.arcade_start(p_game text)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  me  uuid := auth.uid();
  n   int;
  rid bigint;
  at  timestamptz;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if not private.arcade_known(p_game) then
    raise exception 'arcade_game_invalid' using errcode = 'P0001';
  end if;
  perform pg_advisory_xact_lock(hashtextextended('arcade_start:' || me::text, 0));   -- 같은 사람의 시작은 하나씩
  update public.arcade_runs r set status = 'void', reason = 'timeout'
   where r.user_id = me and r.status = 'open' and r.started_at < now() - interval '2 hours';
  select count(*) into n from public.arcade_runs r
   where r.user_id = me and r.started_at > now() - interval '1 hour';
  if n >= 20 then
    raise exception 'arcade_busy' using errcode = 'P0001';
  end if;
  insert into public.arcade_runs (user_id, game, week) values (me, p_game, private.arcade_week(0))
    returning id, started_at into rid, at;
  return jsonb_build_object('run_id', rid, 'started_at', at);
end
$$;

-- 판 끝 → {gems, score, best, rank, cap_left, status}. 내 열린 판이 아니거나 2시간 지났으면 'arcade_run_invalid'.
-- best·rank: 이번 주 이 게임의 내 최고 점수와 등수 (판이 없으면 null, 순위 대상이 아니면 rank null).
create function public.arcade_finish(p_run_id bigint, p_score int, p_counts jsonb)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  me    uuid := auth.uid();
  run   public.arcade_runs;
  cfg   jsonb := private.arcade_cfg();
  secs  numeric;
  why   text;
  st    text;
  today date := private.kst_today();
  cur   date := private.arcade_week(0);
  cap   int := (cfg ->> 'daily_cap')::int;
  given int;
  give  int := 0;
  best  int;
  rk    bigint;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  select * into run from public.arcade_runs r
   where r.id = p_run_id and r.user_id = me and r.status = 'open'
   for update;
  if not found then
    raise exception 'arcade_run_invalid' using errcode = 'P0001';
  end if;
  secs := extract(epoch from now() - run.started_at);
  if secs > 7200 then
    raise exception 'arcade_run_invalid' using errcode = 'P0001', detail = 'void';   -- 열린 채로 남고 다음 시작 때 void
  end if;
  if not private.arcade_known(run.game) then                     -- 확인 함수가 없는 게임 (설정에서 빠진 게임 등)
    raise exception 'arcade_run_invalid' using errcode = 'P0001';
  end if;
  execute format('select private.%I($1, $2, $3, $4)', 'arcade_check_' || run.game)
    into why using p_score, p_counts, secs, cfg -> 'games' -> run.game;
  st := case when why is null then 'done' else 'rejected' end;

  insert into public.arcade_daily (user_id, day, gems) values (me, today, 0) on conflict do nothing;
  select d.gems into given from public.arcade_daily d where d.user_id = me and d.day = today for update;
  if st = 'done' and secs >= (cfg ->> 'min_seconds')::numeric then
    give := least(greatest(p_score, 0) / (cfg ->> 'gem_score')::int, greatest(cap - given, 0));
    if give > 0 then
      update public.arcade_daily d set gems = d.gems + give where d.user_id = me and d.day = today;
    end if;
  end if;

  update public.arcade_runs r
     set ended_at = now(), seconds = round(secs, 1), score = greatest(coalesce(p_score, 0), 0),
         counts = case when jsonb_typeof(p_counts) = 'object' and pg_column_size(p_counts) <= 2048 then p_counts end,
         gems = give, week = cur, status = st, reason = why
   where r.id = run.id;

  select max(r.score) into best from public.arcade_runs r
   where r.user_id = me and r.game = run.game and r.week = cur and r.status = 'done';
  select x.rank into rk from private.arcade_ranked(run.game, cur) x where x.user_id = me;
  return jsonb_build_object('gems', give, 'score', greatest(coalesce(p_score, 0), 0), 'best', best, 'rank', rk,
                            'cap_left', greatest(cap - given - give, 0), 'status', st);
end
$$;

-- 이번 주 순위 → {week, top: [{rank, nickname, score, at}] (50), me: {best, rank} | null, last: {nickname, score} | null}
-- 끝난 주를 먼저 정산함.
create function public.arcade_board(p_game text)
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
              where k.game = p_game and k.week = private.arcade_week(1)));
end
$$;

-- 받지 않은 1등 보상 → [{id, game, week, gems}]. 모든 게임의 끝난 주를 먼저 정산함.
create function public.arcade_inbox()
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
  return coalesce((select jsonb_agg(jsonb_build_object('id', i.id, 'game', i.game, 'week', i.week, 'gems', i.gems)
                                    order by i.id)
                     from public.arcade_inbox i where i.user_id = me and i.claimed_at is null), '[]'::jsonb);
end
$$;

-- 받음 표시 → 이번에 받음으로 바뀐 수 (내 것이고 아직 받지 않은 것만)
create function public.arcade_claim(p_ids bigint[])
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
  update public.arcade_inbox i set claimed_at = now()
   where i.user_id = me and i.id = any (coalesce(p_ids, '{}'::bigint[])) and i.claimed_at is null;
  get diagnostics n = row_count;
  return n;
end
$$;

-- ---------------------------------------------------------------------------
-- 관리 (관리자·주인)
-- ---------------------------------------------------------------------------
-- 설정 바꾸기: p_config 에 있는 칸만 바꿈 (games 는 게임·칸마다). 바뀐 설정 전체를 돌려줌.
create function public.admin_arcade_config(p_config jsonb)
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
  if char_length(cur::text) > 4096 then                                    -- app_config 'arcade' 값 길이 한도
    raise exception 'arcade_config_invalid' using errcode = 'P0001';
  end if;
  insert into public.app_config (key, value, updated_at) values ('arcade', cur::text, now())
    on conflict (key) do update set value = excluded.value, updated_at = excluded.updated_at;
  perform private.admin_note('arcade_config', cur);
  return cur;
end
$$;

-- 이번 주 상위 10판 (순위에 오르는 사람의 done 판) → [{run_id, nickname, score, seconds, at}]
create function public.admin_arcade_top(p_game text)
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  if not private.arcade_known(p_game) then
    raise exception 'arcade_game_invalid' using errcode = 'P0001';
  end if;
  return coalesce((select jsonb_agg(jsonb_build_object('run_id', t.id, 'nickname', t.nickname, 'score', t.score,
                                                       'seconds', t.seconds, 'at', t.ended_at)
                                    order by t.score desc, t.ended_at, t.id)
                     from (select r.id, p.nickname, r.score, r.seconds, r.ended_at
                             from public.arcade_runs r join public.profiles p on p.user_id = r.user_id
                            where r.game = p_game and r.week = private.arcade_week(0) and r.status = 'done'
                              and private.arcade_eligible(r.user_id)
                            order by r.score desc, r.ended_at, r.id
                            limit 10) t), '[]'::jsonb);
end
$$;

-- 판 무효 → true. 정산 전이면 순위에서 빠짐. 준 보석은 회수하지 않음. 없는 판이면 'arcade_run_invalid'.
create function public.admin_arcade_void(p_run_id bigint)
returns boolean
language plpgsql security definer set search_path = ''
as $$
declare
  run public.arcade_runs;
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  select * into run from public.arcade_runs r where r.id = p_run_id for update;
  if not found then
    raise exception 'arcade_run_invalid' using errcode = 'P0001';
  end if;
  update public.arcade_runs r set status = 'void', reason = 'admin' where r.id = p_run_id;
  perform private.admin_note('arcade_void', jsonb_build_object('run_id', run.id, 'user_id', run.user_id, 'game', run.game,
                                                               'score', run.score, 'week', run.week, 'status', run.status));
  return true;
end
$$;

-- ---------------------------------------------------------------------------
-- 실행 권한
-- ---------------------------------------------------------------------------
revoke all on function private.arcade_spec(), private.arcade_game_spec(), private.arcade_known(text),
  private.arcade_num(jsonb, numeric, numeric, boolean), private.arcade_clean(jsonb), private.arcade_cfg(),
  private.arcade_week(int), private.arcade_eligible(uuid), private.arcade_ranked(text, date), private.arcade_int(jsonb),
  private.arcade_check_word_rain(int, jsonb, numeric, jsonb), private.arcade_settle(text)
  from public, anon, authenticated;

revoke all on function public.arcade_config(), public.arcade_start(text), public.arcade_finish(bigint, int, jsonb),
  public.arcade_board(text), public.arcade_inbox(), public.arcade_claim(bigint[]),
  public.admin_arcade_config(jsonb), public.admin_arcade_top(text), public.admin_arcade_void(bigint)
  from public, anon, authenticated;
grant execute on function public.arcade_config() to anon, authenticated;
grant execute on function public.arcade_start(text), public.arcade_finish(bigint, int, jsonb),
  public.arcade_board(text), public.arcade_inbox(), public.arcade_claim(bigint[]),
  public.admin_arcade_config(jsonb), public.admin_arcade_top(text), public.admin_arcade_void(bigint)
  to authenticated;
