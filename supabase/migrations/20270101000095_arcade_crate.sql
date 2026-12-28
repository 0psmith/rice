-- 오락실: 새 게임 '딱 열 상자'(crate). 설계: docs/plans/2026-12-28-오락실-딱-열-상자.md 의 "서버 점수 확인" (이슈 #319)
--
-- 1. arcade_game_spec 에 crate 의 max_bps(초당 최대 묶기)를 더해 '아는 게임'으로 만듦. 서버 범위 1~20, 기본 2 (관리 창은 1~5).
--    앞의 여섯 줄은 그대로. 앱에서는 단어 소나기를 빼지만 word_rain 줄은 남김: 예전 앱의 판을 계속 받고 마지막 주까지 정산해야 함.
--    게시하고 2주쯤 뒤 따로 뺌.
-- 2. private.arcade_check_crate 가 판을 확인함. 앱의 core/arcade/crate/__init__.py 의 check 와 같은 식이고,
--    양쪽 시험이 같은 표본(tests/crate_checks.json, supabase/tests/42_arcade_crate.test.sql)을 씀.
-- 3. 저장된 설정(app_config 'arcade')을 crate 기본값이 든 모양으로 다시 씀(관리자가 바꾼 값은 그대로). 정책 번호가 한 번 오름.
-- 새 표·칸은 없음. 예전 앱은 crate 를 모르므로 부르지 않고, 설정에 든 모르는 게임 칸은 버림.

create or replace function private.arcade_game_spec()
returns table (game text, k text, lo numeric, hi numeric, dflt numeric, whole boolean)
language sql immutable set search_path = ''
as $$
  values ('word_rain'::text, 'max_lps'::text, 1::numeric, 100::numeric, 10::numeric, false),   -- 초당 최대 글자
         ('word_rain', 'stage_words', 1, 1000, 15, true),                                    -- 단계당 단어 수
         ('whack', 'max_cps', 1, 100, 8, false),                                             -- 초당 최대 클릭
         ('night_farm', 'max_kps', 1, 100, 8, false),                                        -- 초당 최대 처치
         ('day_field', 'swarm_kps', 1, 200, 40, false),                                      -- 초당 최대 처치 (범위 공격이라 크게)
         ('garden', 'max_dps', 2, 20, 2, true),                                              -- 초당 최대 놓기
         ('crate', 'max_bps', 1, 20, 2, true)                                                -- 초당 최대 묶기
$$;

-- p_counts = {"crates": 묶어서 거둔 횟수}, p_cfg = 게임 설정 (max_bps 없으면 2)
-- crates 가 없거나 0 이상 정수가 아님                                                             → 'counts'
-- crates <= (서버가 잰 초 + 10) x max_bps. 한 판은 길어야 120초 + 시계 넷 x 3초라, 멈춘 시간이 길어도 132초까지만 침
--   (132 = core/balance/crate.py 의 MAX_SECONDS)                                                 → 아니면 'crates'
-- 한 번에 둘은 묶고, 넷 넘게 묶는 일은 드묾: 2 x crates <= score <= 4 x crates + 10 (안 묶었으면 0)  → 아니면 'score'
create function private.arcade_check_crate(p_score int, p_counts jsonb, p_seconds numeric, p_cfg jsonb)
returns text
language plpgsql immutable set search_path = ''
as $$
declare
  crates bigint := private.arcade_int(p_counts -> 'crates');
  bps    numeric := coalesce((p_cfg ->> 'max_bps')::numeric, 2);
  secs   numeric := least(greatest(coalesce(p_seconds, 0), 0), 132) + 10;
begin
  if jsonb_typeof(p_counts) is distinct from 'object' or crates is null then
    return 'counts';
  end if;
  if crates > secs * bps then
    return 'crates';
  end if;
  if p_score is null or p_score < 2 * crates or p_score > (case when crates > 0 then 4 * crates + 10 else 0 end) then
    return 'score';
  end if;
  return null;
end
$$;

revoke all on function private.arcade_check_crate(int, jsonb, numeric, jsonb) from public, anon, authenticated;

-- 저장된 설정을 crate 칸이 든 모양으로 다시 씀 (app_config 트리거가 정책 번호를 올림)
update public.app_config set value = private.arcade_cfg()::text where key = 'arcade';
