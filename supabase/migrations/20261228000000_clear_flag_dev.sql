-- 관리 창 [풀기](admin_clear_flag)가 농장 기록의 디버그·파일 변경 표시(farm.dev)도 같이 지움 (이슈 #131).
-- 지금까지는 stats 의 표시만 껐기 때문에, 기록에 farm.dev('debug' 또는 'edited')가 남아 있으면
-- 다음에 올릴 때 saves_to_stats 트리거(20261210000000_tamper_guard.sql)가 같은 까닭으로 다시 표시했음.
-- 알고 있는 빈틈: 그 사람 컴퓨터의 저장 파일에는 dev 가 그대로 있어, 풀고 난 뒤 그 기록을 다시 올리면 다시 표시됨
-- (앱이 서버에서 받아 가거나 기록을 초기화하면 사라짐).
-- 기록을 고치는 UPDATE 가 최소 버전·시즌 확인(saves_min_version, saves_season_guard) 등에 막혀도 [풀기] 자체는 성공해야 하므로
-- dev 지우기만 따로 감싸서, 막히면 그냥 넘어감 (stats 표시는 이미 껐음).
create or replace function public.admin_clear_flag(target uuid)
returns void
language plpgsql security definer set search_path = ''
as $$
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  update public.stats s
     set flagged = false, flag_reason = null,
         day_start = (now() at time zone 'Asia/Seoul')::date, day_base = s.total, day_allow = 500000
   where s.user_id = target;
  if not found then
    raise exception 'not_found' using errcode = 'P0001';
  end if;
  -- 표시를 먼저 끈 뒤에 기록을 고침 (saves_to_stats 가 다시 계산할 때 이미 풀린 표시에서 시작)
  begin
    update public.saves s
       set farm = s.farm - 'dev'
     where s.user_id = target
       and jsonb_typeof(s.farm) = 'object'
       and s.farm ? 'dev';
  exception when others then
    null;
  end;
  perform private.admin_note('clear_flag', jsonb_build_object('user_id', target));
end
$$;
