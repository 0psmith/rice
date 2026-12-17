-- 오락실 밤의 농장 지키기: 판 확인(private.arcade_check_night_farm)과 설정. 실행: npx supabase test db
-- 설계: docs/plans/2026-12-17-밤의-농장-지키기.md ("점수 확인")
-- 표본은 tests/night_farm_checks.json 과 같은 값입니다 (tests/test_night_farm_tonight.py 가 둘이 같은지 확인). 하나를 고치면 같이 고칩니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(34);
delete from public.app_config where key = 'min_app_version';   -- 최소 버전 막기(09)와 상관없는 검사이므로 끔

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a3600000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a36@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values ('a3600000-0000-0000-0000-00000000000a', 'Night1', 'user');

-- ---------- 점수 확인 함수 (표본) ----------
select is(private.arcade_check_night_farm(400, '{"wave": 1, "kills": 4, "elites": 0, "bosses": 0}', 20, '{"max_kps": 8}'), null, '첫 웨이브에서 쓰러짐');
select is(private.arcade_check_night_farm(0, '{"wave": 1, "kills": 0, "elites": 0, "bosses": 0}', 0, '{"max_kps": 8}'), null, '아무것도 못 잡음');
select is(private.arcade_check_night_farm(90000, '{"wave": 9, "kills": 160, "elites": 9, "bosses": 1}', 380, '{"max_kps": 8}'), null, '보통 판');
select is(private.arcade_check_night_farm(900000, '{"wave": 20, "kills": 800, "elites": 90, "bosses": 4}', 900, '{"max_kps": 8}'), null, '새벽');
select is(private.arcade_check_night_farm(10, '{"wave": 1, "kills": 1, "elites": 0}', 20, '{"max_kps": 8}'), 'counts', '횟수가 빠짐');
select is(private.arcade_check_night_farm(10, '{"wave": 1, "kills": -1, "elites": 0, "bosses": 0}', 20, '{"max_kps": 8}'), 'counts', '음수');
select is(private.arcade_check_night_farm(10, '{"wave": 1, "kills": 1.5, "elites": 0, "bosses": 0}', 20, '{"max_kps": 8}'), 'counts', '소수');
select is(private.arcade_check_night_farm(10, '{"wave": "1", "kills": 1, "elites": 0, "bosses": 0}', 20, '{"max_kps": 8}'), 'counts', '글자');
select is(private.arcade_check_night_farm(10, '[]', 20, '{"max_kps": 8}'), 'counts', '횟수가 묶음이 아님');
select is(private.arcade_check_night_farm(0, '{"wave": 0, "kills": 0, "elites": 0, "bosses": 0}', 20, '{"max_kps": 8}'), 'wave', '0웨이브');
select is(private.arcade_check_night_farm(0, '{"wave": 21, "kills": 0, "elites": 0, "bosses": 0}', 2000, '{"max_kps": 8}'), 'wave', '21웨이브');
select is(private.arcade_check_night_farm(0, '{"wave": 6, "kills": 0, "elites": 0, "bosses": 0}', 20, '{"max_kps": 8}'), null, '웨이브가 시간보다 빠름 (딱 맞음)');
select is(private.arcade_check_night_farm(0, '{"wave": 7, "kills": 0, "elites": 0, "bosses": 0}', 20, '{"max_kps": 8}'), 'wave', '웨이브가 시간보다 빠름 (넘음)');
select is(private.arcade_check_night_farm(0, '{"wave": 3, "kills": 240, "elites": 0, "bosses": 0}', 20, '{"max_kps": 8}'), null, '초당 처치 (딱 맞음)');
select is(private.arcade_check_night_farm(0, '{"wave": 3, "kills": 241, "elites": 0, "bosses": 0}', 20, '{"max_kps": 8}'), 'kills', '초당 처치 (넘음)');
select is(private.arcade_check_night_farm(0, '{"wave": 3, "kills": 240, "elites": 0, "bosses": 0}', 20, '{"max_kps": 2}'), 'kills', '초당 처치 설정을 낮춤');
select is(private.arcade_check_night_farm(0, '{"wave": 2, "kills": 201, "elites": 0, "bosses": 0}', 500, '{"max_kps": 8}'), 'kills', '웨이브보다 많이 잡음');
select is(private.arcade_check_night_farm(0, '{"wave": 5, "kills": 10, "elites": 10, "bosses": 1}', 500, '{"max_kps": 8}'), 'kills', '정예가 잡은 수보다 많음');
select is(private.arcade_check_night_farm(0, '{"wave": 9, "kills": 100, "elites": 0, "bosses": 2}', 500, '{"max_kps": 8}'), 'kills', '보스가 웨이브보다 많음');
select is(private.arcade_check_night_farm(-1, '{"wave": 1, "kills": 4, "elites": 0, "bosses": 0}', 20, '{"max_kps": 8}'), 'score', '점수 음수');
select is(private.arcade_check_night_farm(6875, '{"wave": 1, "kills": 4, "elites": 0, "bosses": 0}', 20, '{"max_kps": 8}'), null, '점수 상한 (딱 맞음)');
select is(private.arcade_check_night_farm(6876, '{"wave": 1, "kills": 4, "elites": 0, "bosses": 0}', 20, '{"max_kps": 8}'), 'score', '점수 상한 (넘음)');
select is(private.arcade_check_night_farm(156250, '{"wave": 20, "kills": 0, "elites": 0, "bosses": 0}', 900, '{"max_kps": 8}'), null, '새벽 보너스까지 (딱 맞음)');
select is(private.arcade_check_night_farm(156251, '{"wave": 20, "kills": 0, "elites": 0, "bosses": 0}', 900, '{"max_kps": 8}'), 'score', '새벽 보너스까지 (넘음)');
select is(private.arcade_check_night_farm(0, null, 20, '{"max_kps": 8}'), 'counts', '횟수 없음');
select is(private.arcade_check_night_farm(null, '{"wave": 1, "kills": 0, "elites": 0, "bosses": 0}', 20, '{"max_kps": 8}'), 'score', '점수 없음');
select is(private.arcade_check_night_farm(0, '{"wave": 3, "kills": 241, "elites": 0, "bosses": 0}', 20, null), 'kills', '설정이 없으면 초당 8마리');

-- ---------- 설정과 한 판 ----------
select ok(private.arcade_known('night_farm'), 'night_farm 은 아는 게임');
select is((public.arcade_config() -> 'games' -> 'night_farm'), '{"max_kps": 8}'::jsonb, 'arcade_config 의 games 에 night_farm 기본값');
select is((public.arcade_config() -> 'games' -> 'whack'), '{"max_cps": 8}'::jsonb, '다른 게임 설정은 그대로');

set local role authenticated;
select set_config('request.jwt.claims', '{"sub": "a3600000-0000-0000-0000-00000000000a", "role": "authenticated"}', true);
select throws_ok($$ select private.arcade_check_night_farm(0, '{}', 0, '{}') $$, '42501', null, '확인 함수는 직접 부르지 못함');
select ok(set_config('arc.n1', public.arcade_start('night_farm') ->> 'run_id', true) is not null, '판 시작');
reset role;
update public.arcade_runs set started_at = now() - interval '5 minutes' where id = current_setting('arc.n1')::bigint;
set local role authenticated;
select is(public.arcade_finish(current_setting('arc.n1')::bigint, 90000, '{"wave": 9, "kills": 160, "elites": 9, "bosses": 1}') ->> 'status', 'done', '보통 판을 받음');
select is(public.arcade_board('night_farm') -> 'me' ->> 'best', '90000', '순위에 내 최고');
reset role;

select * from finish();
rollback;
