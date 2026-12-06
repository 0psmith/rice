-- 오락실 관리: 이번 주 상위 판을 사람마다 최고 판만 볼 수 있게 (이슈 #33, 주인 결정 2026-12-06)
--
-- 관리 창 오락실 탭의 "이번 주 상위 10판"에 같은 사람이 여러 번 나와 오락실 순위(사람마다 최고 점수)와 달라 보였습니다.
-- admin_arcade_top 에 p_per_user 를 더합니다.
--   - p_per_user = true: 사람마다 무효가 아닌(done) 판 중 최고 점수 한 판만 (같은 점수면 먼저 끝낸 판, 그다음 판 번호).
--     그 판을 [무효]로 하면 다음에 부를 때 그 사람의 다음 최고 판이 나옵니다.
--   - p_per_user = false (기본값): 예전과 같이 모든 done 판.
-- 기본값을 false 로 둔 까닭: 예전 앱은 p_game 만 보내고 모든 판 목록을 기대합니다. 새 앱은 늘 p_per_user 를 보냅니다.
-- 돌려주는 칸({run_id, nickname, score, seconds, at}), 순서(점수 내림차순, 끝낸 때, 판 번호), 10개 한도, 권한은 그대로입니다.
-- 인자 목록이 다르면 Postgres 는 다른 함수(오버로드)로 보므로, 예전 (text) 함수를 지우고 새로 만듭니다
-- (둘 다 두면 PostgREST 가 p_game 만 받은 호출에서 어느 함수인지 고르지 못함).

drop function public.admin_arcade_top(text);

-- 이번 주 상위 10판 (순위에 오르는 사람의 done 판) → [{run_id, nickname, score, seconds, at}]
create function public.admin_arcade_top(p_game text, p_per_user boolean default false)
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
                     from (select c.id, c.nickname, c.score, c.seconds, c.ended_at
                             from (select r.id, p.nickname, r.score, r.seconds, r.ended_at,
                                          row_number() over (partition by r.user_id
                                                             order by r.score desc, r.ended_at, r.id) as n
                                     from public.arcade_runs r join public.profiles p on p.user_id = r.user_id
                                    where r.game = p_game and r.week = private.arcade_week(0) and r.status = 'done'
                                      and private.arcade_eligible(r.user_id)) c
                            where not coalesce(p_per_user, false) or c.n = 1
                            order by c.score desc, c.ended_at, c.id
                            limit 10) t), '[]'::jsonb);
end
$$;

revoke all on function public.admin_arcade_top(text, boolean) from public, anon, authenticated;
grant execute on function public.admin_arcade_top(text, boolean) to authenticated;
