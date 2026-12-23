-- 오락실: 다섯 번째 게임 '또르르 텃밭'(garden). 설계: docs/plans/2026-12-23-또르르-텃밭.md 의 "서버 점수 확인" (이슈 #309)
--
-- 1. arcade_game_spec 에 garden 의 max_dps(초당 최대 놓기)를 더해 '아는 게임'으로 만듦. 서버 범위 2~20 정수, 기본 2 (관리 창은 2~10).
--    게임이 초당 1.67개까지 놓게 하므로 2보다 작으면 멀쩡한 판이 걸림. 앞의 다섯 줄은 그대로.
-- 2. private.arcade_check_garden 이 판을 확인함. 앱의 core/arcade/garden/__init__.py 의 check 와 같은 식이고,
--    양쪽 시험이 같은 표본(tests/garden_checks.json, supabase/tests/41_arcade_garden.test.sql)을 씀.
-- 3. 저장된 설정(app_config 'arcade')을 garden 기본값이 든 모양으로 다시 씀(관리자가 바꾼 값은 그대로). 정책 번호가 한 번 오름.
-- 새 표·칸은 없음. 예전 앱은 garden 을 모르므로 부르지 않고, 설정에 든 모르는 게임 칸은 버림.

create or replace function private.arcade_game_spec()
returns table (game text, k text, lo numeric, hi numeric, dflt numeric, whole boolean)
language sql immutable set search_path = ''
as $$
  values ('word_rain'::text, 'max_lps'::text, 1::numeric, 100::numeric, 10::numeric, false),   -- 초당 최대 글자
         ('word_rain', 'stage_words', 1, 1000, 15, true),                                    -- 단계당 단어 수
         ('whack', 'max_cps', 1, 100, 8, false),                                             -- 초당 최대 클릭
         ('night_farm', 'max_kps', 1, 100, 8, false),                                        -- 초당 최대 처치
         ('day_field', 'swarm_kps', 1, 200, 40, false),                                      -- 초당 최대 처치 (범위 공격이라 크게)
         ('garden', 'max_dps', 2, 20, 2, true)                                               -- 초당 최대 놓기
$$;

-- p_counts = {"drops": 놓은 작물 수, "m1" ~ "m11": k단계 작물 둘을 합친 횟수}, p_cfg = 게임 설정 (max_dps 없으면 2)
-- 열두 횟수가 없거나 0 이상 정수가 아님                                                            → 'counts'
-- drops <= (서버가 잰 초 + 10) x max_dps (앱은 시작 답을 기다리지 않고 판을 시작함)                → 아니면 'drops'
-- k단계 작물은 앞 단계를 합칠 때마다 하나 생기고 합칠 때 둘씩 씀. 모자란 수 = 2 x m(k) - m(k-1) (0 보다 작으면 0).
--   1~5단계에서 모자란 수의 합 <= drops, 6단계부터는 떨어지지 않으므로 모자라면 안 됨              → 아니면 'merges'
-- score = m(k) x 그 단계 점수의 합과 꼭 같음                                                      → 아니면 'score'
create function private.arcade_check_garden(p_score int, p_counts jsonb, p_seconds numeric, p_cfg jsonb)
returns text
language plpgsql immutable set search_path = ''
as $$
declare
  points constant int[] := array[10, 30, 60, 100, 150, 210, 280, 360, 450, 550, 660];   -- core/balance/garden.py 의 POINTS
  drops  bigint := private.arcade_int(p_counts -> 'drops');
  dps    numeric := coalesce((p_cfg ->> 'max_dps')::numeric, 2);
  secs   numeric := greatest(coalesce(p_seconds, 0), 0) + 10;
  m      bigint;
  prev   bigint := 0;       -- 앞 단계를 합친 횟수
  used   numeric := 0;      -- 1~5단계에서 떨어뜨린 것으로 채워야 하는 수
  total  numeric := 0;
  broken boolean := false;
begin
  if jsonb_typeof(p_counts) is distinct from 'object' or drops is null then
    return 'counts';
  end if;
  for i in 1 .. 11 loop
    m := private.arcade_int(p_counts -> ('m' || i));
    if m is null then
      return 'counts';
    end if;
    if i <= 5 then
      used := used + greatest(0, 2 * m - prev);
    elsif 2 * m > prev then
      broken := true;
    end if;
    total := total + m::numeric * points[i];
    prev := m;
  end loop;
  if drops > secs * dps then
    return 'drops';
  end if;
  if broken or used > drops then
    return 'merges';
  end if;
  if p_score is null or p_score <> total then
    return 'score';
  end if;
  return null;
end
$$;

revoke all on function private.arcade_check_garden(int, jsonb, numeric, jsonb) from public, anon, authenticated;

-- 저장된 설정을 garden 칸이 든 모양으로 다시 씀 (app_config 트리거가 정책 번호를 올림)
update public.app_config set value = private.arcade_cfg()::text where key = 'arcade';
