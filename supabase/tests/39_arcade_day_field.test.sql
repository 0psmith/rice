-- 오락실 낮의 들판 지키기: 예전(10분 클리어) 판 확인과 설정. 실행: npx supabase test db
-- 20270101000093 뒤로 예전 식은 private.arcade_check_day_field_v1 이고, 표본은 tests/day_field_checks_v1.json 입니다.
-- 설계: docs/plans/2026-12-20-낮의-들판-지키기.md ("서버 점수 확인", 이슈 #291)
-- 표본은 tests/day_field_checks.json 과 같은 값입니다 (tests/test_day_field_today.py 가 둘이 같은지 확인). 하나를 고치면 같이 고칩니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(42);
delete from public.app_config where key = 'min_app_version';   -- 최소 버전 막기(09)와 상관없는 검사이므로 끔

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a3800000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a38@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values ('a3800000-0000-0000-0000-00000000000a', 'Field1', 'user');

-- ---------- 점수 확인 함수 (표본) ----------
select is(private.arcade_check_day_field_v1(15000, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), null, '정상 클리어');
select is(private.arcade_check_day_field_v1(3000, '{"alive": 250, "kills": 300, "elites": 5, "bosses": 0, "clear": 0, "hp": 0}', 255, '{"swarm_kps": 40}'), null, '정상 실패(250초에 쓰러짐)');
select is(private.arcade_check_day_field_v1(0, '{"alive": 0, "kills": 0, "elites": 0, "bosses": 0, "clear": 0, "hp": 0}', 0, '{"swarm_kps": 40}'), null, '아무것도 못 하고 쓰러짐');
select is(private.arcade_check_day_field_v1(10, '{"kills": 900, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), 'counts', 'alive 칸이 빠짐');
select is(private.arcade_check_day_field_v1(10, '{"alive": 600, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), 'counts', 'kills 칸이 빠짐');
select is(private.arcade_check_day_field_v1(10, '{"alive": 600, "kills": 900, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), 'counts', 'elites 칸이 빠짐');
select is(private.arcade_check_day_field_v1(10, '{"alive": 600, "kills": 900, "elites": 20, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), 'counts', 'bosses 칸이 빠짐');
select is(private.arcade_check_day_field_v1(10, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "hp": 70}', 610, '{"swarm_kps": 40}'), 'counts', 'clear 칸이 빠짐');
select is(private.arcade_check_day_field_v1(10, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": 1}', 610, '{"swarm_kps": 40}'), 'counts', 'hp 칸이 빠짐');
select is(private.arcade_check_day_field_v1(10, '{"alive": 600, "kills": -1, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), 'counts', '음수');
select is(private.arcade_check_day_field_v1(10, '{"alive": 600, "kills": 1.5, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), 'counts', '소수');
select is(private.arcade_check_day_field_v1(10, '{"alive": 600, "kills": "1", "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), 'counts', '글자');
select is(private.arcade_check_day_field_v1(10, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": true, "hp": 70}', 610, '{"swarm_kps": 40}'), 'counts', '참거짓');
select is(private.arcade_check_day_field_v1(10, '[]', 610, '{"swarm_kps": 40}'), 'counts', '횟수가 묶음이 아님');
select is(private.arcade_check_day_field_v1(10, '{"alive": 601, "kills": 900, "elites": 20, "bosses": 2, "clear": 0, "hp": 0}', 700, '{"swarm_kps": 40}'), 'alive', '버틴 시간이 600을 넘음');
select is(private.arcade_check_day_field_v1(10, '{"alive": 599, "kills": 900, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), 'alive', '클리어인데 599초');
select is(private.arcade_check_day_field_v1(10, '{"alive": 250, "kills": 300, "elites": 5, "bosses": 0, "clear": 0, "hp": 10}', 255, '{"swarm_kps": 40}'), 'alive', '실패인데 체력이 남음');
select is(private.arcade_check_day_field_v1(10, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": 1, "hp": 101}', 610, '{"swarm_kps": 40}'), 'alive', '체력 101%');
select is(private.arcade_check_day_field_v1(10, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": 2, "hp": 70}', 610, '{"swarm_kps": 40}'), 'alive', '클리어 칸이 2');
select is(private.arcade_check_day_field_v1(10, '{"alive": 300, "kills": 100, "elites": 0, "bosses": 0, "clear": 0, "hp": 0}', 289, '{"swarm_kps": 40}'), 'alive', '버틴 시간이 서버 초보다 큼');
select is(private.arcade_check_day_field_v1(10, '{"alive": 300, "kills": 100, "elites": 0, "bosses": 0, "clear": 0, "hp": 0}', 290, '{"swarm_kps": 40}'), null, '버틴 시간이 서버 초 + 10 딱 맞음');
select is(private.arcade_check_day_field_v1(10, '{"alive": 100, "kills": 4401, "elites": 0, "bosses": 0, "clear": 0, "hp": 0}', 100, '{"swarm_kps": 40}'), 'kills', '처치가 초당 상한을 넘음');
select is(private.arcade_check_day_field_v1(27600, '{"alive": 100, "kills": 4400, "elites": 0, "bosses": 0, "clear": 0, "hp": 0}', 100, '{"swarm_kps": 40}'), null, '처치가 초당 상한 딱 맞음');
select is(private.arcade_check_day_field_v1(10, '{"alive": 100, "kills": 5, "elites": 3, "bosses": 3, "clear": 0, "hp": 0}', 100, '{"swarm_kps": 40}'), 'kills', '정예와 보스가 처치보다 많음');
select is(private.arcade_check_day_field_v1(10, '{"alive": 299, "kills": 100, "elites": 0, "bosses": 1, "clear": 0, "hp": 0}', 310, '{"swarm_kps": 40}'), 'kills', '5분 전에 보스를 잡음');
select is(private.arcade_check_day_field_v1(10, '{"alive": 539, "kills": 100, "elites": 0, "bosses": 2, "clear": 0, "hp": 0}', 550, '{"swarm_kps": 40}'), 'kills', '9분 전에 보스를 둘 잡음');
select is(private.arcade_check_day_field_v1(10, '{"alive": 300, "kills": 100, "elites": 0, "bosses": 1, "clear": 0, "hp": 0}', 310, '{"swarm_kps": 40}'), null, '5분에 보스 하나');
select is(private.arcade_check_day_field_v1(10, '{"alive": 540, "kills": 100, "elites": 0, "bosses": 2, "clear": 0, "hp": 0}', 550, '{"swarm_kps": 40}'), null, '9분에 보스 둘');
select is(private.arcade_check_day_field_v1(24000, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), null, '점수가 상한 딱 맞음');
select is(private.arcade_check_day_field_v1(24001, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), 'score', '점수가 상한 + 1');
select is(private.arcade_check_day_field_v1(-1, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), 'score', '음수 점수');
select is(private.arcade_check_day_field_v1(10, '{"alive": 100, "kills": 1101, "elites": 0, "bosses": 0, "clear": 0, "hp": 0}', 100, '{"swarm_kps": 10}'), 'kills', '설정이 다르면 처치 상한도 다름');
select is(private.arcade_check_day_field(0, null, 20, '{"swarm_kps": 40}'), 'counts', '횟수 없음');
select is(private.arcade_check_day_field(null, '{"alive": 0, "kills": 0, "elites": 0, "bosses": 0, "clear": 0, "hp": 0}', 20, '{"swarm_kps": 40}'), 'score', '점수 없음');
select is(private.arcade_check_day_field(0, '{"alive": 100, "kills": 4401, "elites": 0, "bosses": 0, "clear": 0, "hp": 0}', 100, null), 'kills', '설정이 없으면 초당 40마리');

-- ---------- 설정과 한 판 ----------
select ok(private.arcade_known('day_field'), 'day_field 는 아는 게임');
select is((public.arcade_config() -> 'games' -> 'day_field'), '{"swarm_kps": 40}'::jsonb, 'arcade_config 의 games 에 day_field 기본값');
select is((public.arcade_config() -> 'games' -> 'night_farm'), '{"max_kps": 8}'::jsonb, '다른 게임 설정은 그대로');

set local role authenticated;
select set_config('request.jwt.claims', '{"sub": "a3800000-0000-0000-0000-00000000000a", "role": "authenticated"}', true);
select throws_ok($$ select private.arcade_check_day_field(0, '{}', 0, '{}') $$, '42501', null, '확인 함수는 직접 부르지 못함');
select ok(set_config('arc.d1', public.arcade_start('day_field') ->> 'run_id', true) is not null, '판 시작');
reset role;
update public.arcade_runs set started_at = now() - interval '5 minutes' where id = current_setting('arc.d1')::bigint;
set local role authenticated;
select is(public.arcade_finish(current_setting('arc.d1')::bigint, 3000, '{"alive": 250, "kills": 300, "elites": 5, "bosses": 0, "clear": 0, "hp": 0}') ->> 'status', 'done', '보통 판을 받음');
select is(public.arcade_board('day_field') -> 'me' ->> 'best', '3000', '순위에 내 최고');
reset role;

select * from finish();
rollback;
