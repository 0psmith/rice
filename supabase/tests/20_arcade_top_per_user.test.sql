-- 오락실 관리: admin_arcade_top 의 사람마다 최고 판(p_per_user). 실행: npx supabase test db
-- 마이그레이션: 20261221000000_arcade_top_per_user.sql (이슈 #33). 판은 서버 안의 일(postgres)로 직접 넣고,
-- 판 번호는 set_config('top.*') 에 둡니다. 테스트 안에서 now() 는 늘 같으므로 끝낸 때는 now() - 간격으로 다르게 둡니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(20);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔
delete from public.app_config where key = 'min_app_version';

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a2000000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a20@test.local', now(), now()),
  ('b2000000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b20@test.local', now(), now()),
  ('c2000000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c20@test.local', now(), now()),
  ('a2000000-0000-0000-0000-0000000000ad', 'authenticated', 'authenticated', 'ad20@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a2000000-0000-0000-0000-00000000000a', 'Top1', 'user'),
  ('b2000000-0000-0000-0000-00000000000b', 'Top2', 'user'),
  ('c2000000-0000-0000-0000-00000000000c', 'Top3', 'user'),
  ('a2000000-0000-0000-0000-0000000000ad', 'TopAdm', 'admin');

create function pg_temp.run(uid uuid, score int, ago int, st text default 'done') returns bigint language sql as $$
  insert into public.arcade_runs (user_id, game, started_at, ended_at, seconds, score, week, status)
  values (uid, 'word_rain', now() - make_interval(secs => ago + 60), now() - make_interval(secs => ago), 60, score,
          private.arcade_week(0), st)
  returning id
$$;

-- Top1: 9000, 8000, 7000 / Top2: 8500 두 번(먼저 낸 판이 위) / Top3: 무효 판뿐 / 지난 주 판은 안 보임
select set_config('top.r1', pg_temp.run('a2000000-0000-0000-0000-00000000000a', 9000, 500)::text, true);
select set_config('top.r2', pg_temp.run('a2000000-0000-0000-0000-00000000000a', 8000, 400)::text, true);
select set_config('top.r3', pg_temp.run('a2000000-0000-0000-0000-00000000000a', 7000, 300)::text, true);
select set_config('top.r4', pg_temp.run('b2000000-0000-0000-0000-00000000000b', 8500, 450)::text, true);
select set_config('top.r5', pg_temp.run('b2000000-0000-0000-0000-00000000000b', 8500, 100)::text, true);
select set_config('top.r6', pg_temp.run('c2000000-0000-0000-0000-00000000000c', 9900, 200, 'void')::text, true);
select set_config('top.r7', pg_temp.run('c2000000-0000-0000-0000-00000000000c', 9950, 150, 'rejected')::text, true);
insert into public.arcade_runs (user_id, game, started_at, ended_at, seconds, score, week, status)
values ('c2000000-0000-0000-0000-00000000000c', 'word_rain', now() - interval '8 days', now() - interval '8 days', 60, 99999,
        private.arcade_week(1), 'done');

-- ---------- 함수 모양 ----------
select has_function('public', 'admin_arcade_top', array['text', 'boolean'], '새 모양 (p_game, p_per_user)');
select hasnt_function('public', 'admin_arcade_top', array['text'], '예전 (text) 함수는 없음 (오버로드가 겹치지 않게)');

-- ---------- 권한 ----------
select set_config('request.jwt.claims', '{"sub":"a2000000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.admin_arcade_top('word_rain', true) $$, 'P0001', 'not_admin', '일반 사용자는 사람별 목록도 못 봄');
reset role;
set local role anon;
select throws_ok($$ select public.admin_arcade_top('word_rain', true) $$, '42501', null, 'anon 은 부르지 못함');
reset role;

select set_config('request.jwt.claims', '{"sub":"a2000000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.admin_arcade_top('nope', true) $$, 'P0001', 'arcade_game_invalid', '모르는 게임은 거절');

-- ---------- 예전 호출(p_game 만)은 예전처럼 모든 판 ----------
select is((select jsonb_agg(e -> 'run_id') from jsonb_array_elements(public.admin_arcade_top('word_rain')) e),
          jsonb_build_array(current_setting('top.r1')::bigint, current_setting('top.r4')::bigint, current_setting('top.r5')::bigint,
                            current_setting('top.r2')::bigint, current_setting('top.r3')::bigint),
          '인자 하나로 부르면 모든 done 판 (점수 내림차순, 같은 점수는 먼저 끝낸 판)');
select is(public.admin_arcade_top('word_rain'), public.admin_arcade_top('word_rain', false), '기본값은 false 와 같음');
select is(public.admin_arcade_top('word_rain', null), public.admin_arcade_top('word_rain', false), 'null 도 모든 판');
select is((public.admin_arcade_top('word_rain', false) -> 0) - 'at',
          jsonb_build_object('run_id', current_setting('top.r1')::bigint, 'nickname', 'Top1', 'score', 9000, 'seconds', 60),
          '돌려주는 칸은 예전과 같음');

-- ---------- 사람마다 최고 판 ----------
select is((select jsonb_agg(e -> 'run_id') from jsonb_array_elements(public.admin_arcade_top('word_rain', true)) e),
          jsonb_build_array(current_setting('top.r1')::bigint, current_setting('top.r4')::bigint),
          '사람마다 한 판: Top1 9000, Top2 는 8500 중 먼저 낸 판 (무효·rejected 뿐인 Top3, 지난 주 판은 없음)');
select is((select array_agg(k order by k) from jsonb_object_keys(public.admin_arcade_top('word_rain', true) -> 0) k),
          array['at', 'nickname', 'run_id', 'score', 'seconds'], '사람별 목록도 칸이 같음');
select is(public.admin_arcade_top('word_rain', true) -> 1 ->> 'nickname', 'Top2', '두 번째 줄은 Top2');

-- ---------- 무효 뒤 그 사람의 다음 최고 판 ----------
select is(public.admin_arcade_void(current_setting('top.r1')::bigint), true, 'Top1 9000점 판 무효');
select is((select jsonb_agg(e -> 'run_id') from jsonb_array_elements(public.admin_arcade_top('word_rain', true)) e),
          jsonb_build_array(current_setting('top.r4')::bigint, current_setting('top.r2')::bigint),
          '무효 뒤 Top2 8500이 1등, Top1 은 다음 최고 8000점 판');
select is(jsonb_array_length(public.admin_arcade_top('word_rain', false)), 4, '모든 판 목록에서도 무효 판은 빠짐');
select is(public.admin_arcade_void(current_setting('top.r4')::bigint), true, 'Top2 먼저 낸 8500점 판 무효');
select is(public.admin_arcade_top('word_rain', true) -> 0 ->> 'run_id', current_setting('top.r5'),
          '같은 점수의 다른 판이 그 사람의 최고로 올라옴');
reset role;

-- ---------- 10개 한도: 모든 판은 10개에서 자르고, 사람별은 사람 수 ----------
select pg_temp.run('a2000000-0000-0000-0000-00000000000a', 100 + g, 1000 + g) from generate_series(1, 12) g;
select set_config('request.jwt.claims', '{"sub":"a2000000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
set local role authenticated;
select is(jsonb_array_length(public.admin_arcade_top('word_rain', false)), 10, '모든 판은 10개까지');
select is(jsonb_array_length(public.admin_arcade_top('word_rain', true)), 2, '사람별은 판이 많아도 사람마다 한 줄');
-- 의심 표시가 된 사람은 사람별 목록에서도 빠짐
reset role;
insert into public.stats (user_id, flagged, flag_reason) values ('b2000000-0000-0000-0000-00000000000b', true, 'rate')
  on conflict (user_id) do update set flagged = true, flag_reason = 'rate';
set local role authenticated;
select is((select jsonb_agg(e ->> 'nickname') from jsonb_array_elements(public.admin_arcade_top('word_rain', true)) e),
          '["Top1"]'::jsonb, '순위 대상이 아닌 사람(매크로 의심)은 빠짐');
reset role;

select * from finish();
rollback;
