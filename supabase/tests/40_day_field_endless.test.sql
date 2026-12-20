-- 오락실 낮의 들판 지키기: 끝없는 판의 판 확인(private.arcade_check_day_field)과 예전 앱 판 막기. 실행: npx supabase test db
-- 설계: docs/plans/2026-12-20-낮의-들판-끝없는-판.md ("서버 점수 확인", 이슈 #297)
-- 표본은 tests/day_field_checks.json 과 같은 값입니다 (tests/test_day_field_today.py 가 둘이 같은지 확인). 하나를 고치면 같이 고칩니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(42);
delete from public.app_config where key = 'min_app_version';   -- 최소 버전 막기(09)는 아래에서 값을 바꿔 가며 따로 봄

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a4000000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a40@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values ('a4000000-0000-0000-0000-00000000000a', 'Field2', 'user');

-- ---------- 점수 확인 함수 (표본) ----------
select is(private.arcade_check_day_field(20000, '{"alive": 430, "kills": 900, "elites": 12, "bosses": 3}', 435, '{"swarm_kps": 40}'), null, '정상(7분에 쓰러짐)');
select is(private.arcade_check_day_field(500000, '{"alive": 1800, "kills": 20000, "elites": 200, "bosses": 14}', 1805, '{"swarm_kps": 40}'), null, '정상(30분 해 질 녘)');
select is(private.arcade_check_day_field(0, '{"alive": 0, "kills": 0, "elites": 0, "bosses": 0}', 0, '{"swarm_kps": 40}'), null, '아무것도 못 하고 쓰러짐');
select is(private.arcade_check_day_field(10, '{"kills": 900, "elites": 12, "bosses": 3}', 435, '{"swarm_kps": 40}'), 'counts', 'alive 칸이 빠짐');
select is(private.arcade_check_day_field(10, '{"alive": 430, "elites": 12, "bosses": 3}', 435, '{"swarm_kps": 40}'), 'counts', 'kills 칸이 빠짐');
select is(private.arcade_check_day_field(10, '{"alive": 430, "kills": 900, "bosses": 3}', 435, '{"swarm_kps": 40}'), 'counts', 'elites 칸이 빠짐');
select is(private.arcade_check_day_field(10, '{"alive": 430, "kills": 900, "elites": 12}', 435, '{"swarm_kps": 40}'), 'counts', 'bosses 칸이 빠짐');
select is(private.arcade_check_day_field(10, '{"alive": 430, "kills": -1, "elites": 12, "bosses": 3}', 435, '{"swarm_kps": 40}'), 'counts', '음수');
select is(private.arcade_check_day_field(10, '{"alive": 430, "kills": 1.5, "elites": 12, "bosses": 3}', 435, '{"swarm_kps": 40}'), 'counts', '소수');
select is(private.arcade_check_day_field(10, '{"alive": 430, "kills": "1", "elites": 12, "bosses": 3}', 435, '{"swarm_kps": 40}'), 'counts', '글자');
select is(private.arcade_check_day_field(10, '{"alive": 430, "kills": 900, "elites": 12, "bosses": true}', 435, '{"swarm_kps": 40}'), 'counts', '참거짓');
select is(private.arcade_check_day_field(10, '[]', 435, '{"swarm_kps": 40}'), 'counts', '횟수가 묶음이 아님');
select is(private.arcade_check_day_field(10, '{"alive": 1801, "kills": 900, "elites": 12, "bosses": 3}', 1900, '{"swarm_kps": 40}'), 'alive', '버틴 시간이 1800을 넘음');
select is(private.arcade_check_day_field(10, '{"alive": 300, "kills": 100, "elites": 0, "bosses": 0}', 289, '{"swarm_kps": 40}'), 'alive', '버틴 시간이 서버 초보다 큼');
select is(private.arcade_check_day_field(10, '{"alive": 300, "kills": 100, "elites": 0, "bosses": 0}', 290, '{"swarm_kps": 40}'), null, '버틴 시간이 서버 초 + 10 딱 맞음');
select is(private.arcade_check_day_field(10, '{"alive": 100, "kills": 4401, "elites": 0, "bosses": 0}', 100, '{"swarm_kps": 40}'), 'kills', '처치가 초당 상한을 넘음');
select is(private.arcade_check_day_field(10, '{"alive": 100, "kills": 4400, "elites": 0, "bosses": 0}', 100, '{"swarm_kps": 40}'), null, '처치가 초당 상한 딱 맞음');
select is(private.arcade_check_day_field(10, '{"alive": 300, "kills": 3, "elites": 2, "bosses": 2}', 300, '{"swarm_kps": 40}'), 'kills', '정예와 보스가 처치보다 많음');
select is(private.arcade_check_day_field(10, '{"alive": 149, "kills": 100, "elites": 0, "bosses": 1}', 160, '{"swarm_kps": 40}'), 'kills', '2:30 전에 보스를 잡음');
select is(private.arcade_check_day_field(10, '{"alive": 150, "kills": 100, "elites": 0, "bosses": 1}', 160, '{"swarm_kps": 40}'), null, '2:30에 보스 하나');
select is(private.arcade_check_day_field(10, '{"alive": 420, "kills": 500, "elites": 10, "bosses": 3}', 425, '{"swarm_kps": 40}'), null, '7:00에 보스 셋');
select is(private.arcade_check_day_field(10, '{"alive": 419, "kills": 500, "elites": 10, "bosses": 3}', 425, '{"swarm_kps": 40}'), 'kills', '6:59에 보스 셋');
select is(private.arcade_check_day_field(21150, '{"alive": 420, "kills": 500, "elites": 10, "bosses": 3}', 425, '{"swarm_kps": 40}'), null, '점수가 상한 딱 맞음');
select is(private.arcade_check_day_field(21151, '{"alive": 420, "kills": 500, "elites": 10, "bosses": 3}', 425, '{"swarm_kps": 40}'), 'score', '점수가 상한 + 1');
select is(private.arcade_check_day_field(-1, '{"alive": 430, "kills": 900, "elites": 12, "bosses": 3}', 435, '{"swarm_kps": 40}'), 'score', '음수 점수');
select is(private.arcade_check_day_field(10, '{"alive": 100, "kills": 1101, "elites": 0, "bosses": 0}', 100, '{"swarm_kps": 10}'), 'kills', '설정이 다르면 처치 상한도 다름');
select is(private.arcade_check_day_field(15000, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), null, '예전 앱 판(클리어 칸이 있음)은 예전 식');
select is(private.arcade_check_day_field(10, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": 1, "hp": 101}', 610, '{"swarm_kps": 40}'), 'alive', '예전 앱 판의 체력 101%');
select is(private.arcade_check_day_field(0, null, 20, '{"swarm_kps": 40}'), 'counts', '횟수 없음');
select is(private.arcade_check_day_field(null, '{"alive": 0, "kills": 0, "elites": 0, "bosses": 0}', 20, '{"swarm_kps": 40}'), 'score', '점수 없음');
select is(private.arcade_check_day_field(0, '{"alive": 100, "kills": 4401, "elites": 0, "bosses": 0}', 100, null), 'kills', '설정이 없으면 초당 40마리');

-- ---------- 예전 앱 판: min_app_version 이 day_field_endless_from 이상이면 거절 ----------
select is((select value from public.app_config where key = 'day_field_endless_from'), '2.17.0', '기준 버전 행');
select is(private.arcade_check_day_field(15000, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), null, 'min_app_version 이 없으면 예전 식');
insert into public.app_config (key, value) values ('min_app_version', '2.16.0');
select is(private.arcade_check_day_field(15000, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), null, 'min_app_version 2.16.0 이면 예전 식');
select is(private.arcade_check_day_field(24001, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), 'score', '예전 식의 점수 상한');
update public.app_config set value = '2.17.0' where key = 'min_app_version';
select is(private.arcade_check_day_field(15000, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), 'counts', 'min_app_version 2.17.0 이면 예전 판 거절');
select is(private.arcade_check_day_field(20000, '{"alive": 430, "kills": 900, "elites": 12, "bosses": 3}', 435, '{"swarm_kps": 40}'), null, '새 판은 그대로');
update public.app_config set value = '2.17.1' where key = 'min_app_version';
select is(private.arcade_check_day_field(15000, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), 'counts', 'min_app_version 이 더 높아도 거절');
delete from public.app_config where key = 'day_field_endless_from';
select is(private.arcade_check_day_field(15000, '{"alive": 600, "kills": 900, "elites": 20, "bosses": 2, "clear": 1, "hp": 70}', 610, '{"swarm_kps": 40}'), null, '기준 버전 행이 없으면 예전 식');
delete from public.app_config where key = 'min_app_version';

-- ---------- 한 판 (새 횟수로 끝냄) ----------
set local role authenticated;
select set_config('request.jwt.claims', '{"sub": "a4000000-0000-0000-0000-00000000000a", "role": "authenticated"}', true);
select throws_ok($$ select private.arcade_check_day_field_v1(0, '{}', 0, '{}') $$, '42501', null, '예전 확인 함수도 직접 부르지 못함');
select ok(set_config('arc.e1', public.arcade_start('day_field') ->> 'run_id', true) is not null, '판 시작');
reset role;
update public.arcade_runs set started_at = now() - interval '8 minutes' where id = current_setting('arc.e1')::bigint;
set local role authenticated;
select is(public.arcade_finish(current_setting('arc.e1')::bigint, 20000, '{"alive": 430, "kills": 900, "elites": 12, "bosses": 3}') ->> 'status', 'done', '끝없는 판을 받음');
reset role;

select * from finish();
rollback;
