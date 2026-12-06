-- 두더지 잡기 기본 점수 10 -> 30 (이슈 #122). 앱 core/arcade/whack.py 의 POINTS 와 같아야 함.
-- 점수 확인(private.arcade_check_whack)의 상한만 3배로 넓힘: 예전 앱(10점)의 점수도 그대로 받음.
-- 새 앱보다 먼저 올려야 함 (안 올린 서버는 새 앱의 높은 점수를 'score' 로 거절함). 나머지 규칙은 20261219000000_arcade_whack.sql 그대로.
--   0 <= score <= hits x 30 x stage x 3 (콤보 최대) x 3 (황금)                → 아니면 'score'
create or replace function private.arcade_check_whack(p_score int, p_counts jsonb, p_seconds numeric, p_cfg jsonb)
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
  if p_score is null or p_score < 0 or p_score > hits * 30 * stage * 3 * 3 then
    return 'score';
  end if;
  return null;
end
$$;
