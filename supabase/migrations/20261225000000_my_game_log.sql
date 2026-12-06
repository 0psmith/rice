-- 내 플레이 기록 보기 (my_game_log): 뽑기 창 '이력' 탭이 로그인한 사람 자기 뽑기 이력을 서버에서 읽음 (이슈 #110, 주인 결정 2026-12-06)
-- 표 game_log 와 줄 모양은 20261223000000_game_log.sql 그대로이고, 이 파일은 읽는 함수와 색인만 더합니다 (있던 함수·표는 바꾸지 않음).
--
-- my_game_log(p_kind, p_limit, p_before) -> {"rows": [{id, cid, at, created_at, device_id, device_name, app_version, kind, data}], "more"}
--   - 로그인한 사람 자기 줄만 (auth.uid()). 오류: not_logged_in, game_log_invalid (모르는 종류).
--   - p_kind: 종류 하나 (기본 'gacha'). null 이면 모든 종류.
--   - 최근 것(id 가 큰 것)이 위. p_limit 은 1~200, 비우면 50. p_before 를 주면 id 가 그보다 작은 줄만 (다음 쪽 읽기:
--     앞 쪽 마지막 줄의 id 를 넘김). more 는 이 쪽 뒤에 줄이 더 있는지.
--   - id 순서 = 서버가 받은 순서 (오프라인에서 모아 둔 줄은 나중에 받아 위에 올 수 있음. at 은 앱 시계 그대로 돌려줌).
--   - cid 를 같이 돌려주어 앱이 아직 보내지 못한 줄(game_log.json)과 겹치지 않게 합칠 수 있게 합니다.
--   - 읽기만 하므로 관리 기록(admin_log)에는 남기지 않음.

-- 종류별 최근 줄 (사용자, 종류, id 내림차순): my_game_log 의 거르기와 다음 쪽 읽기가 씀
create index game_log_user_kind_idx on public.game_log (user_id, kind, id desc);

create function public.my_game_log(p_kind text default 'gacha', p_limit int default 50, p_before bigint default null)
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
declare
  me    uuid := auth.uid();
  v_lim int := least(greatest(coalesce(p_limit, 50), 1), 200);
  v_rows jsonb;
  v_n   int;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if p_kind is not null and not (p_kind = any (private.game_log_kinds())) then
    raise exception 'game_log_invalid' using errcode = 'P0001';
  end if;
  select coalesce(jsonb_agg(jsonb_build_object('id', g.id, 'cid', g.cid, 'at', g.at, 'created_at', g.created_at,
                                               'device_id', g.device_id, 'device_name', d.device_name,
                                               'app_version', g.app_version, 'kind', g.kind, 'data', g.data)
                            order by g.id desc), '[]'::jsonb),
         count(*)::int
    into v_rows, v_n
    from (select * from public.game_log x
           where x.user_id = me and (p_kind is null or x.kind = p_kind) and (p_before is null or x.id < p_before)
           order by x.id desc limit v_lim + 1) g
    left join public.devices d on d.user_id = g.user_id and d.device_id = g.device_id;
  if v_n > v_lim then                                     -- 하나 더 읽어 뒤에 줄이 더 있는지 봄 (그 줄은 빼고 돌려줌)
    v_rows := v_rows - v_lim;
  end if;
  return jsonb_build_object('rows', v_rows, 'more', v_n > v_lim);
end
$$;

revoke all on function public.my_game_log(text, int, bigint) from public, anon, authenticated;
grant execute on function public.my_game_log(text, int, bigint) to authenticated;
