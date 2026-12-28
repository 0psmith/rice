-- 오락실 딱 열 상자: 판 확인과 설정. 실행: npx supabase test db
-- 설계: docs/plans/2026-12-28-오락실-딱-열-상자.md ("서버 점수 확인", 이슈 #319)
-- 표본은 tests/crate_checks.json 과 같은 값입니다 (tests/test_crate_core.py 가 둘이 같은지 확인). 하나를 고치면 같이 고칩니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(33);
delete from public.app_config where key = 'min_app_version';   -- 최소 버전 막기(09)와 상관없는 검사이므로 끔

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a4200000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a42@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values ('a4200000-0000-0000-0000-00000000000a', 'Crate1', 'user');

-- ---------- 점수 확인 함수 (표본) ----------
select is(private.arcade_check_crate(120, '{"crates": 48}', 125, '{"max_bps": 2}'), null, '정상 판');
select is(private.arcade_check_crate(0, '{"crates": 0}', 120, '{"max_bps": 2}'), null, '아무것도 안 한 판');
select is(private.arcade_check_crate(96, '{"crates": 48}', 120, '{"max_bps": 2}'), null, '둘씩만 묶음');
select is(private.arcade_check_crate(95, '{"crates": 48}', 120, '{"max_bps": 2}'), 'score', '점수가 가장 적은 것보다 하나 적음');
select is(private.arcade_check_crate(202, '{"crates": 48}', 120, '{"max_bps": 2}'), null, '점수가 가장 많은 것과 같음');
select is(private.arcade_check_crate(203, '{"crates": 48}', 120, '{"max_bps": 2}'), 'score', '점수가 가장 많은 것보다 하나 많음');
select is(private.arcade_check_crate(1, '{"crates": 0}', 120, '{"max_bps": 2}'), 'score', '하나도 안 묶었는데 점수가 있음');
select is(private.arcade_check_crate(600, '{"crates": 260}', 120, '{"max_bps": 2}'), null, '묶은 수가 한계와 같음');
select is(private.arcade_check_crate(600, '{"crates": 261}', 120, '{"max_bps": 2}'), 'crates', '묶은 수가 한계보다 하나 많음');
select is(private.arcade_check_crate(600, '{"crates": 284}', 3600, '{"max_bps": 2}'), null, '오래 멈춰도 132초까지만 침');
select is(private.arcade_check_crate(600, '{"crates": 285}', 3600, '{"max_bps": 2}'), 'crates', '오래 멈춘 판의 한계보다 하나 많음');
select is(private.arcade_check_crate(600, '{"crates": 261}', 120, '{"max_bps": 3}'), null, '설정을 3 으로 올리면 통과');
select is(private.arcade_check_crate(60, '{"crates": 21}', -50, '{"max_bps": 2}'), 'crates', '흐른 초가 음수면 0 으로 봄');
select is(private.arcade_check_crate(0, '{"crates": -1}', 120, '{"max_bps": 2}'), 'counts', 'crates 가 음수');
select is(private.arcade_check_crate(3, '{"crates": 1.5}', 120, '{"max_bps": 2}'), 'counts', 'crates 가 소수');
select is(private.arcade_check_crate(3, '{"crates": true}', 120, '{"max_bps": 2}'), 'counts', 'crates 가 참거짓');
select is(private.arcade_check_crate(6, '{"crates": "3"}', 120, '{"max_bps": 2}'), 'counts', 'crates 가 글자');
select is(private.arcade_check_crate(0, '{"crates": null}', 120, '{"max_bps": 2}'), 'counts', 'crates 가 없음(null)');
select is(private.arcade_check_crate(0, '{}', 120, '{"max_bps": 2}'), 'counts', 'crates 칸이 빠짐');
select is(private.arcade_check_crate(0, null, 120, '{"max_bps": 2}'), 'counts', '횟수 없음');
select is(private.arcade_check_crate(null, '{"crates": 3}', 120, '{"max_bps": 2}'), 'score', '점수 없음');
select is(private.arcade_check_crate(-2, '{"crates": 0}', 120, '{"max_bps": 2}'), 'score', '점수가 음수');
select is(private.arcade_check_crate(1, '{"crates": 9999}', 120, '{"max_bps": 2}'), 'crates', '까닭의 차례: 묶은 수가 점수보다 먼저');
select is(private.arcade_check_crate(600, '{"crates": 261}', 120, '{}'), 'crates', '설정이 없으면 초당 2번');

-- ---------- 설정과 한 판 ----------
select ok(private.arcade_known('crate'), 'crate 는 아는 게임');
select ok(private.arcade_known('word_rain'), '단어 소나기도 아직 아는 게임 (예전 앱의 판과 마지막 주 정산)');
select is((public.arcade_config() -> 'games' -> 'crate'), '{"max_bps": 2}'::jsonb, 'arcade_config 의 games 에 crate 기본값');
select is((public.arcade_config() -> 'games' -> 'garden'), '{"max_dps": 2}'::jsonb, '다른 게임 설정은 그대로');

set local role authenticated;
select set_config('request.jwt.claims', '{"sub": "a4200000-0000-0000-0000-00000000000a", "role": "authenticated"}', true);
select throws_ok($$ select private.arcade_check_crate(0, '{}', 0, '{}') $$, '42501', null, '확인 함수는 직접 부르지 못함');
select ok(set_config('arc.d1', public.arcade_start('crate') ->> 'run_id', true) is not null, '판 시작');
reset role;
update public.arcade_runs set started_at = now() - interval '125 seconds' where id = current_setting('arc.d1')::bigint;
set local role authenticated;
select is(public.arcade_finish(current_setting('arc.d1')::bigint, 120, '{"crates": 48}') ->> 'status', 'done', '보통 판을 받음');
select is(public.arcade_board('crate') -> 'me' ->> 'best', '120', '순위에 내 최고');
select ok(set_config('arc.d2', public.arcade_start('word_rain') ->> 'run_id', true) is not null, '예전 앱의 단어 소나기 판도 시작됨');
reset role;

select * from finish();
rollback;
