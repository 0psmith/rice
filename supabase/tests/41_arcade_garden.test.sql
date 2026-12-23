-- 오락실 또르르 텃밭: 판 확인과 설정. 실행: npx supabase test db
-- 설계: docs/plans/2026-12-23-또르르-텃밭.md ("서버 점수 확인", 이슈 #309)
-- 표본은 tests/garden_checks.json 과 같은 값입니다 (tests/test_garden_today.py 가 둘이 같은지 확인). 하나를 고치면 같이 고칩니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(38);
delete from public.app_config where key = 'min_app_version';   -- 최소 버전 막기(09)와 상관없는 검사이므로 끔

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a4100000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a41@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values ('a4100000-0000-0000-0000-00000000000a', 'Garden1', 'user');

-- ---------- 점수 확인 함수 (표본) ----------
select is(private.arcade_check_garden(9780, '{"drops": 150, "m1": 10, "m2": 12, "m3": 14, "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), null, '정상 판');
select is(private.arcade_check_garden(0, '{"drops": 12, "m1": 0, "m2": 0, "m3": 0, "m4": 0, "m5": 0, "m6": 0, "m7": 0, "m8": 0, "m9": 0, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), null, '하나도 못 합친 판');
select is(private.arcade_check_garden(0, '{"drops": 0, "m1": 0, "m2": 0, "m3": 0, "m4": 0, "m5": 0, "m6": 0, "m7": 0, "m8": 0, "m9": 0, "m10": 0, "m11": 0}', 0, '{"max_dps": 2}'), null, '아무것도 안 한 판');
select is(private.arcade_check_garden(9780, '{"drops": 88, "m1": 10, "m2": 12, "m3": 14, "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), null, '딱 맞게 쓴 판(떨어뜨린 수 = 합치는 데 든 수)');
select is(private.arcade_check_garden(9780, '{"drops": 87, "m1": 10, "m2": 12, "m3": 14, "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), 'merges', '떨어뜨린 수가 하나 모자람');
select is(private.arcade_check_garden(9780, '{"drops": 150, "m1": 10, "m2": 12, "m3": -1, "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), 'counts', 'm3 이 음수');
select is(private.arcade_check_garden(9780, '{"drops": 150, "m1": 10, "m2": 12, "m3": 1.5, "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), 'counts', 'm3 이 소수');
select is(private.arcade_check_garden(9780, '{"drops": 150, "m1": 10, "m2": 12, "m3": true, "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), 'counts', 'm3 이 참거짓');
select is(private.arcade_check_garden(9780, '{"drops": 150, "m1": 10, "m2": 12, "m3": "3", "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), 'counts', 'm3 이 글자');
select is(private.arcade_check_garden(9780, '{"drops": 150, "m1": 10, "m2": 12, "m3": null, "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), 'counts', 'm3 이 없음(null)');
select is(private.arcade_check_garden(9780, '{"m1": 10, "m2": 12, "m3": 14, "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), 'counts', 'drops 칸이 빠짐');
select is(private.arcade_check_garden(9780, '{"drops": 150, "m2": 12, "m3": 14, "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), 'counts', 'm1 칸이 빠짐');
select is(private.arcade_check_garden(9780, '{"drops": 150, "m1": 10, "m2": 12, "m3": 14, "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0}', 300, '{"max_dps": 2}'), 'counts', 'm11 칸이 빠짐');
select is(private.arcade_check_garden(0, '{"drops": 220, "m1": 0, "m2": 0, "m3": 0, "m4": 0, "m5": 0, "m6": 0, "m7": 0, "m8": 0, "m9": 0, "m10": 0, "m11": 0}', 100, '{"max_dps": 2}'), null, '놓은 수가 한계와 같음');
select is(private.arcade_check_garden(0, '{"drops": 221, "m1": 0, "m2": 0, "m3": 0, "m4": 0, "m5": 0, "m6": 0, "m7": 0, "m8": 0, "m9": 0, "m10": 0, "m11": 0}', 100, '{"max_dps": 2}'), 'drops', '놓은 수가 한계보다 하나 많음');
select is(private.arcade_check_garden(0, '{"drops": 221, "m1": 0, "m2": 0, "m3": 0, "m4": 0, "m5": 0, "m6": 0, "m7": 0, "m8": 0, "m9": 0, "m10": 0, "m11": 0}', 100, '{"max_dps": 3}'), null, '설정을 3 으로 올리면 통과');
select is(private.arcade_check_garden(0, '{"drops": 21, "m1": 0, "m2": 0, "m3": 0, "m4": 0, "m5": 0, "m6": 0, "m7": 0, "m8": 0, "m9": 0, "m10": 0, "m11": 0}', -50, '{"max_dps": 2}'), 'drops', '흐른 초가 음수면 0 으로 봄');
select is(private.arcade_check_garden(10, '{"drops": 1, "m1": 1, "m2": 0, "m3": 0, "m4": 0, "m5": 0, "m6": 0, "m7": 0, "m8": 0, "m9": 0, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), 'merges', '블루베리 하나로 합침');
select is(private.arcade_check_garden(10, '{"drops": 2, "m1": 1, "m2": 0, "m3": 0, "m4": 0, "m5": 0, "m6": 0, "m7": 0, "m8": 0, "m9": 0, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), null, '블루베리 둘을 합침');
select is(private.arcade_check_garden(510, '{"drops": 4, "m1": 0, "m2": 0, "m3": 0, "m4": 0, "m5": 2, "m6": 1, "m7": 0, "m8": 0, "m9": 0, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), null, '감 넷을 떨어뜨려 사과까지');
select is(private.arcade_check_garden(360, '{"drops": 4, "m1": 0, "m2": 0, "m3": 0, "m4": 0, "m5": 1, "m6": 1, "m7": 0, "m8": 0, "m9": 0, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), 'merges', '사과 하나로 합침');
select is(private.arcade_check_garden(660, '{"drops": 200, "m1": 0, "m2": 0, "m3": 0, "m4": 0, "m5": 0, "m6": 0, "m7": 0, "m8": 0, "m9": 0, "m10": 0, "m11": 1}', 300, '{"max_dps": 2}'), 'merges', '합치지 않은 호박');
select is(private.arcade_check_garden(27240, '{"drops": 128, "m1": 0, "m2": 0, "m3": 0, "m4": 0, "m5": 64, "m6": 32, "m7": 16, "m8": 8, "m9": 4, "m10": 2, "m11": 1}', 300, '{"max_dps": 2}'), null, '호박 둘까지(감 128개)');
select is(private.arcade_check_garden(27240, '{"drops": 127, "m1": 0, "m2": 0, "m3": 0, "m4": 0, "m5": 64, "m6": 32, "m7": 16, "m8": 8, "m9": 4, "m10": 2, "m11": 1}', 300, '{"max_dps": 2}'), 'merges', '감 127개로 호박 둘');
select is(private.arcade_check_garden(9781, '{"drops": 150, "m1": 10, "m2": 12, "m3": 14, "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), 'score', '점수가 1 많음');
select is(private.arcade_check_garden(9779, '{"drops": 150, "m1": 10, "m2": 12, "m3": 14, "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), 'score', '점수가 1 적음');
select is(private.arcade_check_garden(-10, '{"drops": 3, "m1": 0, "m2": 0, "m3": 0, "m4": 0, "m5": 0, "m6": 0, "m7": 0, "m8": 0, "m9": 0, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), 'score', '점수가 음수');
select is(private.arcade_check_garden(5, '{"drops": 9999, "m1": 0, "m2": 0, "m3": 0, "m4": 0, "m5": 0, "m6": 0, "m7": 0, "m8": 0, "m9": 0, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), 'drops', '까닭의 차례: 놓은 수가 점수보다 먼저');
select is(private.arcade_check_garden(0, null, 20, '{"max_dps": 2}'), 'counts', '횟수 없음');
select is(private.arcade_check_garden(null, '{"drops": 150, "m1": 10, "m2": 12, "m3": 14, "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0, "m11": 0}', 300, '{"max_dps": 2}'), 'score', '점수 없음');
select is(private.arcade_check_garden(9780, '{"drops": 150, "m1": 10, "m2": 12, "m3": 14, "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0, "m11": 0}', 60, null), 'drops', '설정이 없으면 초당 2개');

-- ---------- 설정과 한 판 ----------
select ok(private.arcade_known('garden'), 'garden 은 아는 게임');
select is((public.arcade_config() -> 'games' -> 'garden'), '{"max_dps": 2}'::jsonb, 'arcade_config 의 games 에 garden 기본값');
select is((public.arcade_config() -> 'games' -> 'day_field'), '{"swarm_kps": 40}'::jsonb, '다른 게임 설정은 그대로');

set local role authenticated;
select set_config('request.jwt.claims', '{"sub": "a4100000-0000-0000-0000-00000000000a", "role": "authenticated"}', true);
select throws_ok($$ select private.arcade_check_garden(0, '{}', 0, '{}') $$, '42501', null, '확인 함수는 직접 부르지 못함');
select ok(set_config('arc.d1', public.arcade_start('garden') ->> 'run_id', true) is not null, '판 시작');
reset role;
update public.arcade_runs set started_at = now() - interval '5 minutes' where id = current_setting('arc.d1')::bigint;
set local role authenticated;
select is(public.arcade_finish(current_setting('arc.d1')::bigint, 9780, '{"drops": 150, "m1": 10, "m2": 12, "m3": 14, "m4": 16, "m5": 18, "m6": 9, "m7": 4, "m8": 2, "m9": 1, "m10": 0, "m11": 0}') ->> 'status', 'done', '보통 판을 받음');
select is(public.arcade_board('garden') -> 'me' ->> 'best', '9780', '순위에 내 최고');
reset role;

select * from finish();
rollback;
