-- 오락실: 두 번째 게임 '두더지 잡기'(whack)와, 게임마다 따로 세는 하루 상한·판 시작 제한.
-- 설계: docs/plans/2026-12-05-두더지-잡기.md 의 "1부 서버"(게임별 상한)와 "서버 확인"(private.arcade_check_whack) (주인 결정 2026-12-05)
--
-- 1. 하루 상한: arcade_daily 에 game 칸을 더하고 기본 키를 (user_id, day, game) 으로 바꿈. 상한(daily_cap)은 그대로 한 숫자이지만
--    게임마다 따로 셈. 있던 줄은 모두 word_rain 으로 이전(그때는 word_rain 하나뿐이었으므로 그대로 맞음).
--    칸을 더한 뒤 default 는 지움: 새 줄은 늘 게임을 적어야 함.
-- 2. arcade_finish: 오늘 준 수를 (나, 오늘, 그 판의 게임) 줄에서 읽고 더함. cap_left 도 그 게임 기준.
--    인자와 돌려주는 모양은 그대로이므로 예전 앱의 호출은 그대로 됨(예전 앱은 word_rain 만 부르고, 게임 줄이 따로 생기는 것을 모름).
-- 3. arcade_start: 1시간 안 시작 수를 그 게임의 판만 세고 한도 60 (한 판이 1분쯤이라 한 게임을 쉬지 않고 해도 60번을 넘지 않음).
--    예전에는 모든 게임을 합쳐 20번이었음.
-- 4. 두더지 잡기: arcade_game_spec 에 whack 의 max_cps(초당 최대 클릭)를 더해 '아는 게임'으로 만들고,
--    private.arcade_check_whack 이 판을 확인함 (앱의 core/arcade/whack.py 의 check 와 같은 식).
--    서버 범위는 1~100으로 넓게 둠(관리 창 범위 1~30은 앱 쪽이 좁힘). 저장된 설정(app_config 'arcade')도 whack 기본값이 든 모양으로
--    한 번 다시 써서(관리자가 바꾼 값은 그대로) 정책 번호가 한 번 오르고, 켜 있는 앱이 새 설정을 받음.
-- 예전 앱: whack 을 모르므로 arcade_start('whack') 를 부르지 않음. word_rain 호출은 모양이 같음.

-- ---------------------------------------------------------------------------
-- 하루 보석 표: 게임마다 한 줄
-- ---------------------------------------------------------------------------
alter table public.arcade_daily
  add column game text not null default 'word_rain' check (char_length(game) between 1 and 32);   -- 있던 줄은 word_rain
alter table public.arcade_daily alter column game drop default;
alter table public.arcade_daily drop constraint arcade_daily_pkey;
alter table public.arcade_daily add primary key (user_id, day, game);

-- ---------------------------------------------------------------------------
-- 게임마다의 칸: whack 의 max_cps 를 더함
-- ---------------------------------------------------------------------------
create or replace function private.arcade_game_spec()
returns table (game text, k text, lo numeric, hi numeric, dflt numeric, whole boolean)
language sql immutable set search_path = ''
as $$
  values ('word_rain'::text, 'max_lps'::text, 1::numeric, 100::numeric, 10::numeric, false),   -- 초당 최대 글자
         ('word_rain', 'stage_words', 1, 1000, 15, true),                                    -- 단계당 단어 수
         ('whack', 'max_cps', 1, 100, 8, false)                                              -- 초당 최대 클릭
$$;

-- 저장된 설정을 whack 칸이 든 모양으로 다시 씀 (바뀐 값은 없고, app_config 트리거가 정책 번호를 올림)
update public.app_config set value = private.arcade_cfg()::text where key = 'arcade';

-- ---------------------------------------------------------------------------
-- 점수 확인: 두더지 잡기
-- ---------------------------------------------------------------------------
-- p_counts = {"hits": 잡은 두더지, "taps": 마당 안을 누른 수, "stage": 오른 최고 단계}, p_cfg = 게임 설정 (max_cps 없으면 8)
-- 앱은 서버 시작 답을 기다리지 않고 판을 시작하므로 서버가 잰 시간이 게임 시간보다 짧을 수 있어, 흐른 초에 10초 여유를 줌.
--   taps <= (흐른 초 + 10) x max_cps, hits <= taps                          → 아니면 'taps'
--   1 <= stage <= 6, stage <= 1 + floor((흐른 초 + 10) / 10)                 → 아니면 'stage'
--   0 <= score <= hits x 10 x stage x 3 (콤보 최대) x 3 (황금)                → 아니면 'score'
--   횟수가 없거나 0 이상 정수가 아님                                           → 'counts'
create function private.arcade_check_whack(p_score int, p_counts jsonb, p_seconds numeric, p_cfg jsonb)
returns text
language plpgsql immutable set search_path = ''
as $$
declare
  hits  bigint := private.arcade_int(p_counts -> 'hits');
  taps  bigint := private.arcade_int(p_counts -> 'taps');
  stage bigint := private.arcade_int(p_counts -> 'stage');
  cps   numeric := coalesce((p_cfg ->> 'max_cps')::numeric, 8);
  secs  numeric := greatest(coalesce(p_seconds, 0), 0) + 10;
begin
  if jsonb_typeof(p_counts) is distinct from 'object' or hits is null or taps is null or stage is null then
    return 'counts';
  end if;
  if taps > secs * cps or hits > taps then
    return 'taps';
  end if;
  if stage < 1 or stage > 6 or stage > 1 + floor(secs / 10) then
    return 'stage';
  end if;
  if p_score is null or p_score < 0 or p_score > hits * 10 * stage * 3 * 3 then
    return 'score';
  end if;
  return null;
end
$$;

-- ---------------------------------------------------------------------------
-- 판 시작: 1시간 안에 그 게임을 60번 시작했으면 'arcade_busy'
-- ---------------------------------------------------------------------------
create or replace function public.arcade_start(p_game text)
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
   where r.user_id = me and r.game = p_game and r.started_at > now() - interval '1 hour';
  if n >= 60 then
    raise exception 'arcade_busy' using errcode = 'P0001';
  end if;
  insert into public.arcade_runs (user_id, game, week) values (me, p_game, private.arcade_week(0))
    returning id, started_at into rid, at;
  return jsonb_build_object('run_id', rid, 'started_at', at);
end
$$;

-- ---------------------------------------------------------------------------
-- 판 끝: 오늘 준 보석과 상한을 게임마다 셈 (인자·돌려주는 모양은 그대로)
-- ---------------------------------------------------------------------------
create or replace function public.arcade_finish(p_run_id bigint, p_score int, p_counts jsonb)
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

  -- 오늘(끝낸 때의 한국 시각 날짜) 이 게임으로 준 보석: (나, 오늘, 게임) 줄
  insert into public.arcade_daily (user_id, day, game, gems) values (me, today, run.game, 0) on conflict do nothing;
  select d.gems into given from public.arcade_daily d
   where d.user_id = me and d.day = today and d.game = run.game for update;
  if st = 'done' and secs >= (cfg ->> 'min_seconds')::numeric then
    give := least(greatest(p_score, 0) / (cfg ->> 'gem_score')::int, greatest(cap - given, 0));
    if give > 0 then
      update public.arcade_daily d set gems = d.gems + give
       where d.user_id = me and d.day = today and d.game = run.game;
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

-- ---------------------------------------------------------------------------
-- 실행 권한: 새 함수만 적음 (create or replace 한 함수는 기존 권한이 그대로)
-- ---------------------------------------------------------------------------
revoke all on function private.arcade_check_whack(int, jsonb, numeric, jsonb) from public, anon, authenticated;
