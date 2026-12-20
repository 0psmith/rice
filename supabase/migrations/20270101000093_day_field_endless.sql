-- 오락실 낮의 들판 지키기: 끝없는 판의 점수 확인. 설계: docs/plans/2026-12-20-낮의-들판-끝없는-판.md 의 "서버 점수 확인" (이슈 #297)
--
-- 1. 예전 식(10분 클리어, 20270101000092)을 private.arcade_check_day_field_v1 로 그대로 남김.
-- 2. app_config 'day_field_endless_from' = 이 기능이 들어간 앱 버전(2.17.0). 게시 번호가 다르면 이 행만 고칩니다:
--      update public.app_config set value = '<버전>' where key = 'day_field_endless_from';
-- 3. private.arcade_check_day_field 를 새 식으로 바꿈.
--    - p_counts 에 clear 칸이 있으면 예전 앱의 판: min_app_version 과 day_field_endless_from 이 둘 다 있고
--      min_app_version >= day_field_endless_from 이면 'counts'(거절), 아니면 예전 식(_v1)으로 확인.
--      그래서 게시 뒤 min_app_version 을 올리는 순간 예전 앱의 판도 저절로 막힘 (min_app_version 은 arcade_finish 를 막지 않음).
--    - app_config 를 읽으므로 immutable 이 아니라 stable.
-- 설정(arcade_game_spec, swarm_kps)은 그대로이고 저장된 설정도 다시 쓰지 않음. app_config 에 day_field_endless_from 행을 넣으므로
-- 정책 번호는 한 번 오름(policy_bump: 켜 있는 앱이 한 번 전체를 다시 받을 뿐).

-- ---------- 1. 예전 식 ----------
create function private.arcade_check_day_field_v1(p_score int, p_counts jsonb, p_seconds numeric, p_cfg jsonb)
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

revoke all on function private.arcade_check_day_field_v1(int, jsonb, numeric, jsonb) from public, anon, authenticated;

-- ---------- 2. 예전 판을 막는 기준 버전 ----------
insert into public.app_config (key, value) values ('day_field_endless_from', '2.17.0') on conflict (key) do nothing;

-- ---------- 3. 새 식 ----------
-- p_counts = {"alive": 버틴 초, "kills": 잡은 수(정예·보스 포함), "elites": 정예, "bosses": 보스}, p_cfg = 게임 설정 (swarm_kps 없으면 40)
-- secs = 서버가 잰 초 + 10, heat = 1 + 0.5 x (alive 의 분, 정수)
--   네 횟수가 없거나 0 이상 정수가 아님                                                    → 'counts'
--   alive <= 1800, alive <= secs                                                          → 아니면 'alive'
--   kills <= secs x swarm_kps, elites + bosses <= kills, bosses <= 그때까지 나온 보스 수      → 아니면 'kills'
--     (2:30·5:00 에 하나씩, 7:00 부터 2분마다 하나. 앱 core/arcade/day_field/spawn.py 의 boss_count)
--   0 <= score <= 1.2 x (10 x alive + heat x (5 x kills + 20 x elites) + 500 x bosses x (bosses + 1))  → 아니면 'score'
--     (보스 점수는 n번째로 잡은 보스 1000 x n 이라 합이 1000 x (1 + … + bosses))
create or replace function private.arcade_check_day_field(p_score int, p_counts jsonb, p_seconds numeric, p_cfg jsonb)
returns text
language plpgsql stable set search_path = ''
as $$
declare
  alive  bigint := private.arcade_int(p_counts -> 'alive');
  kills  bigint := private.arcade_int(p_counts -> 'kills');
  elites bigint := private.arcade_int(p_counts -> 'elites');
  bosses bigint := private.arcade_int(p_counts -> 'bosses');
  kps    numeric := coalesce((p_cfg ->> 'swarm_kps')::numeric, 40);
  secs   numeric := greatest(coalesce(p_seconds, 0), 0) + 10;
  heat numeric := 1 + 0.5 * (alive / 60);
  min_v  int[];
  from_v int[];
begin
  if jsonb_typeof(p_counts) = 'object' and p_counts ? 'clear' then
    select private.version_parts(value) into min_v from public.app_config where key = 'min_app_version';
    select private.version_parts(value) into from_v from public.app_config where key = 'day_field_endless_from';
    if min_v is not null and from_v is not null and min_v >= from_v then
      return 'counts';
    end if;
    return private.arcade_check_day_field_v1(p_score, p_counts, p_seconds, p_cfg);
  end if;
  if jsonb_typeof(p_counts) is distinct from 'object'
     or alive is null or kills is null or elites is null or bosses is null then
    return 'counts';
  end if;
  if alive > 1800 or alive > secs then
    return 'alive';
  end if;
  if kills > secs * kps or elites + bosses > kills
     or bosses > (case when alive >= 150 then 1 else 0 end) + (case when alive >= 300 then 1 else 0 end)
                 + (case when alive >= 420 then 1 + (alive - 420) / 120 else 0 end) then
    return 'kills';
  end if;
  if p_score is null or p_score < 0
     or p_score > 1.2 * (10 * alive + heat * (5 * kills + 20 * elites) + 500 * bosses * (bosses + 1)) then
    return 'score';
  end if;
  return null;
end
$$;

revoke all on function private.arcade_check_day_field(int, jsonb, numeric, jsonb) from public, anon, authenticated;
