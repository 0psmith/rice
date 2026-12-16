-- 오락실: 세 번째 게임 '밤의 농장 지키기'(night_farm). 설계: docs/plans/2026-12-17-밤의-농장-지키기.md 의 "점수 확인" (이슈 #274)
--
-- 1. arcade_game_spec 에 night_farm 의 max_kps(초당 최대 처치)를 더해 '아는 게임'으로 만듦. 서버 범위 1~100 (관리 창은 1~30).
-- 2. private.arcade_check_night_farm 이 판을 확인함. 앱의 core/arcade/night_farm/__init__.py 의 check 와 같은 식이고,
--    양쪽 시험이 같은 표본(tests/night_farm_checks.json, supabase/tests/37_arcade_night_farm.test.sql)을 씀.
-- 3. 저장된 설정(app_config 'arcade')을 night_farm 기본값이 든 모양으로 다시 씀(관리자가 바꾼 값은 그대로). 정책 번호가 한 번 오름.
-- 새 표·칸은 없음. 예전 앱은 night_farm 을 모르므로 부르지 않고, 설정에 든 모르는 게임 칸은 버림.

create or replace function private.arcade_game_spec()
returns table (game text, k text, lo numeric, hi numeric, dflt numeric, whole boolean)
language sql immutable set search_path = ''
as $$
  values ('word_rain'::text, 'max_lps'::text, 1::numeric, 100::numeric, 10::numeric, false),   -- 초당 최대 글자
         ('word_rain', 'stage_words', 1, 1000, 15, true),                                    -- 단계당 단어 수
         ('whack', 'max_cps', 1, 100, 8, false),                                             -- 초당 최대 클릭
         ('night_farm', 'max_kps', 1, 100, 8, false)                                         -- 초당 최대 처치
$$;

-- p_counts = {"wave": 시작한 최고 웨이브, "kills": 잡은 수(정예·보스 포함), "elites": 정예, "bosses": 보스}, p_cfg = 게임 설정 (max_kps 없으면 8)
-- secs = 서버가 잰 초 + 10 (앱은 시작 답을 기다리지 않고 판을 시작함)
--   횟수가 없거나 0 이상 정수가 아님                                                                  → 'counts'
--   1 <= wave <= 20, wave <= 1 + secs / 6                                                             → 아니면 'wave'
--   kills <= secs x max_kps, kills <= 100 x wave, elites + bosses <= kills, bosses <= wave / 5 (내림)  → 아니면 'kills'
--   0 <= score <= 1.25 (규칙 배율 최대) x (5 (콤보 최대) x (250 x kills + 500 x elites + 5000 x bosses)
--                 + 250 x wave x (wave + 1) + 20웨이브면 20000)                                        → 아니면 'score'
create function private.arcade_check_night_farm(p_score int, p_counts jsonb, p_seconds numeric, p_cfg jsonb)
returns text
language plpgsql immutable set search_path = ''
as $$
declare
  wave   bigint := private.arcade_int(p_counts -> 'wave');
  kills  bigint := private.arcade_int(p_counts -> 'kills');
  elites bigint := private.arcade_int(p_counts -> 'elites');
  bosses bigint := private.arcade_int(p_counts -> 'bosses');
  kps    numeric := coalesce((p_cfg ->> 'max_kps')::numeric, 8);
  secs   numeric := greatest(coalesce(p_seconds, 0), 0) + 10;
begin
  if jsonb_typeof(p_counts) is distinct from 'object' or wave is null or kills is null or elites is null or bosses is null then
    return 'counts';
  end if;
  if wave < 1 or wave > 20 or wave > 1 + secs / 6 then
    return 'wave';
  end if;
  if kills > secs * kps or kills > 100 * wave or elites + bosses > kills or bosses > wave / 5 then
    return 'kills';
  end if;
  if p_score is null or p_score < 0
     or p_score > 1.25 * (5 * (250 * kills + 500 * elites + 5000 * bosses) + 250 * wave * (wave + 1)
                          + case when wave = 20 then 20000 else 0 end) then
    return 'score';
  end if;
  return null;
end
$$;

revoke all on function private.arcade_check_night_farm(int, jsonb, numeric, jsonb) from public, anon, authenticated;

-- 저장된 설정을 night_farm 칸이 든 모양으로 다시 씀 (app_config 트리거가 정책 번호를 올림)
update public.app_config set value = private.arcade_cfg()::text where key = 'arcade';
