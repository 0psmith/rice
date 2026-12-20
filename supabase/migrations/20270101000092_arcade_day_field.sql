-- 오락실: 네 번째 게임 '낮의 들판 지키기'(day_field). 설계: docs/plans/2026-12-20-낮의-들판-지키기.md 의 "서버 점수 확인" (이슈 #291)
--
-- 1. arcade_game_spec 에 day_field 의 swarm_kps(초당 최대 처치)를 더해 '아는 게임'으로 만듦. 서버 범위 1~200, 기본 40 (관리 창은 1~100).
--    범위 칸 이름이 밤의 농장의 max_kps 와 겹치지 않게 swarm_kps 로 함. 앞의 네 줄은 그대로.
-- 2. private.arcade_check_day_field 가 판을 확인함. 앱의 core/arcade/day_field/__init__.py 의 check 와 같은 식이고,
--    양쪽 시험이 같은 표본(tests/day_field_checks.json, supabase/tests/39_arcade_day_field.test.sql)을 씀.
-- 3. 저장된 설정(app_config 'arcade')을 day_field 기본값이 든 모양으로 다시 씀(관리자가 바꾼 값은 그대로). 정책 번호가 한 번 오름.
-- 새 표·칸은 없음. 예전 앱은 day_field 를 모르므로 부르지 않고, 설정에 든 모르는 게임 칸은 버림.

create or replace function private.arcade_game_spec()
returns table (game text, k text, lo numeric, hi numeric, dflt numeric, whole boolean)
language sql immutable set search_path = ''
as $$
  values ('word_rain'::text, 'max_lps'::text, 1::numeric, 100::numeric, 10::numeric, false),   -- 초당 최대 글자
         ('word_rain', 'stage_words', 1, 1000, 15, true),                                    -- 단계당 단어 수
         ('whack', 'max_cps', 1, 100, 8, false),                                             -- 초당 최대 클릭
         ('night_farm', 'max_kps', 1, 100, 8, false),                                        -- 초당 최대 처치
         ('day_field', 'swarm_kps', 1, 200, 40, false)                                       -- 초당 최대 처치 (범위 공격이라 크게)
$$;

-- p_counts = {"alive": 버틴 초, "kills": 잡은 수(정예·보스 포함), "elites": 정예, "bosses": 보스, "clear": 클리어 0/1,
--             "hp": 클리어 때 남은 체력 %(아니면 0)}, p_cfg = 게임 설정 (swarm_kps 없으면 40)
-- secs = 서버가 잰 초 + 10 (앱은 시작 답을 기다리지 않고 판을 시작함)
--   여섯 횟수가 없거나 0 이상 정수가 아님                                                              → 'counts'
--   alive <= 600, alive <= secs, clear <= 1, hp <= 100, clear = 1 이면 alive = 600, clear = 0 이면 hp = 0 → 아니면 'alive'
--   kills <= secs x swarm_kps, elites + bosses <= kills, bosses <= (alive >= 300) + (alive >= 540)      → 아니면 'kills'
--   0 <= score <= 1.2 (규칙 배율 최대) x (10 x alive + 5 x kills + 20 x elites + 1000 x bosses
--                                        + clear x (5000 + 30 x hp))                                   → 아니면 'score'
create function private.arcade_check_day_field(p_score int, p_counts jsonb, p_seconds numeric, p_cfg jsonb)
returns text
language plpgsql immutable set search_path = ''
as $$
declare
  alive  bigint := private.arcade_int(p_counts -> 'alive');
  kills  bigint := private.arcade_int(p_counts -> 'kills');
  elites bigint := private.arcade_int(p_counts -> 'elites');
  bosses bigint := private.arcade_int(p_counts -> 'bosses');
  clr    bigint := private.arcade_int(p_counts -> 'clear');
  hp     bigint := private.arcade_int(p_counts -> 'hp');
  kps    numeric := coalesce((p_cfg ->> 'swarm_kps')::numeric, 40);
  secs   numeric := greatest(coalesce(p_seconds, 0), 0) + 10;
begin
  if jsonb_typeof(p_counts) is distinct from 'object'
     or alive is null or kills is null or elites is null or bosses is null or clr is null or hp is null then
    return 'counts';
  end if;
  if alive > 600 or alive > secs or clr > 1 or hp > 100 or (clr = 1 and alive <> 600) or (clr = 0 and hp <> 0) then
    return 'alive';
  end if;
  if kills > secs * kps or elites + bosses > kills
     or bosses > (case when alive >= 300 then 1 else 0 end) + (case when alive >= 540 then 1 else 0 end) then
    return 'kills';
  end if;
  if p_score is null or p_score < 0
     or p_score > 1.2 * (10 * alive + 5 * kills + 20 * elites + 1000 * bosses + clr * (5000 + 30 * hp)) then
    return 'score';
  end if;
  return null;
end
$$;

revoke all on function private.arcade_check_day_field(int, jsonb, numeric, jsonb) from public, anon, authenticated;

-- 저장된 설정을 day_field 칸이 든 모양으로 다시 씀 (app_config 트리거가 정책 번호를 올림)
update public.app_config set value = private.arcade_cfg()::text where key = 'arcade';
