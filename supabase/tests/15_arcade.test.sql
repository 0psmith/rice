-- 오락실: 설정, 판 시작·끝 확인, 하루 상한, 주간 순위, 지난 주 1~3등 우편함(정산), 관리 RPC, 권한.
-- 판 보석은 20261231000001_arcade_no_gems.sql 부터 늘 0 (daily_cap 0, arcade_daily 를 쓰지 않음, 이슈 #162): 그 뒤 모양으로 확인합니다.
-- 1~3등 보상·podium·우편함(arcade_mailbox)은 17_arcade_podium 에서 자세히 봅니다 (20261218000000_arcade_podium.sql). 실행: npx supabase test db
-- 테스트 안에서 now() 는 늘 같으므로, "시간이 흐름"은 서버 안의 일(postgres)로 started_at·ended_at 을 지난 때로 바꿔 흉내 냅니다.
-- 판 번호는 사용자 권한에서 받은 값을 set_config('arc.*') 에 두고 current_setting 으로 다시 씁니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(118);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔
delete from public.app_config where key = 'min_app_version';

create function pg_temp.head() returns bigint language sql as $$ select (public.policy_head() ->> 'version')::bigint $$;
create function pg_temp.wk(n int) returns date language sql as $$ select r.d_from from private.period_range('week', n) r $$;
create temp table mark (v bigint);
insert into mark values (0);
-- 사용자 권한에서도 쓰도록 주 시작일을 설정 값으로
select set_config('arc.w0', pg_temp.wk(0)::text, true), set_config('arc.w1', pg_temp.wk(1)::text, true),
       set_config('arc.w2', pg_temp.wk(2)::text, true);

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a1500000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a15@test.local', now(), now()),
  ('b1500000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b15@test.local', now(), now()),
  ('c1500000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c15@test.local', now(), now()),
  ('d1500000-0000-0000-0000-00000000000d', 'authenticated', 'authenticated', 'd15@test.local', now(), now()),
  ('e1500000-0000-0000-0000-00000000000e', 'authenticated', 'authenticated', 'e15@test.local', now(), now()),
  ('f1500000-0000-0000-0000-00000000000f', 'authenticated', 'authenticated', 'f15@test.local', now(), now()),
  ('a1500000-0000-0000-0000-0000000000ad', 'authenticated', 'authenticated', 'ad15@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a1500000-0000-0000-0000-00000000000a', 'Arc1', 'user'),
  ('b1500000-0000-0000-0000-00000000000b', 'Arc2', 'user'),
  ('c1500000-0000-0000-0000-00000000000c', 'Arc3', 'user'),      -- 매크로 의심
  ('d1500000-0000-0000-0000-00000000000d', 'Arc4', 'user'),      -- 농장에 dev 표시
  ('e1500000-0000-0000-0000-00000000000e', 'Arc5', 'user'),      -- 전체 순위 비공개
  ('f1500000-0000-0000-0000-00000000000f', 'Arc6', 'user'),
  ('a1500000-0000-0000-0000-0000000000ad', 'ArcAdm', 'admin');
insert into public.saves (user_id, farm, level, total) values
  ('c1500000-0000-0000-0000-00000000000c', '{"coins": 1}', 3, 100),
  ('d1500000-0000-0000-0000-00000000000d', '{"coins": 1, "dev": "debug"}', 3, 100);
update public.stats set flagged = true, flag_reason = 'rate' where user_id = 'c1500000-0000-0000-0000-00000000000c';
update public.profiles set public_rank = false where user_id = 'e1500000-0000-0000-0000-00000000000e';

-- ---------- 설정과 권한 ----------
select is((select value::jsonb from public.app_config where key = 'arcade'),
          '{"gem_score": 500, "daily_cap": 0, "weekly_bonus": 50, "weekly_bonus_2": 30, "weekly_bonus_3": 15, "min_seconds": 10,
            "games": {"word_rain": {"max_lps": 10, "stage_words": 15}, "whack": {"max_cps": 8}, "night_farm": {"max_kps": 8}, "day_field": {"swarm_kps": 40}, "garden": {"max_dps": 2}, "crate": {"max_bps": 2}}}'::jsonb,
          '마이그레이션이 기본 설정을 넣음 (판 보석을 없애며 daily_cap 0)');
set local role anon;
select is(public.arcade_config(),
          '{"gem_score": 500, "daily_cap": 0, "weekly_bonus": 50, "weekly_bonus_2": 30, "weekly_bonus_3": 15, "min_seconds": 10,
            "games": {"word_rain": {"max_lps": 10, "stage_words": 15}, "whack": {"max_cps": 8}, "night_farm": {"max_kps": 8}, "day_field": {"swarm_kps": 40}, "garden": {"max_dps": 2}, "crate": {"max_bps": 2}}}'::jsonb,
          '로그인 안 해도 설정을 읽음');
select throws_ok($$ select public.arcade_start('word_rain') $$, '42501', null, '로그인 안 하면 판을 시작하지 못함');
select throws_ok($$ select public.arcade_board('word_rain') $$, '42501', null, '로그인 안 하면 순위를 못 읽음');
select throws_ok($$ select * from public.arcade_runs $$, '42501', null, '판 표는 직접 못 읽음 (anon)');
reset role;

select set_config('request.jwt.claims', '', true);
set local role authenticated;
select throws_ok($$ select public.arcade_start('word_rain') $$, 'P0001', 'not_logged_in', '토큰 없이 부르면 not_logged_in');
select throws_ok($$ select * from public.arcade_runs $$, '42501', null, '판 표는 직접 못 읽음 (authenticated)');
select throws_ok($$ select * from public.arcade_daily $$, '42501', null, '하루 표는 직접 못 읽음');
select throws_ok($$ select * from public.arcade_weeks $$, '42501', null, '정산 표는 직접 못 읽음');
select throws_ok($$ select * from public.arcade_inbox $$, '42501', null, '우편함 표는 직접 못 읽음');
reset role;

-- ---------- 점수 확인 함수 ----------
select is(private.arcade_check_word_rain(1700, '{"words": 20, "letters": 100, "stage": 2}', 60,
                                         '{"max_lps": 10, "stage_words": 15}'), null, '맞는 판은 null');
select is(private.arcade_check_word_rain(100, '{"words": 1, "letters": 621, "stage": 1}', 60,
                                         '{"max_lps": 10, "stage_words": 15}'), 'letters', '글자가 초 x 최대 + 20 넘음');
select is(private.arcade_check_word_rain(100, '{"words": 1, "letters": 620, "stage": 1}', 60,
                                         '{"max_lps": 10, "stage_words": 15}'), null, '글자가 딱 한도면 됨');
select is(private.arcade_check_word_rain(100, '{"words": 14, "letters": 100, "stage": 2}', 60,
                                         '{"max_lps": 10, "stage_words": 15}'), 'stage', '단계가 1 + 단어 / 단계당 단어 넘음');
select is(private.arcade_check_word_rain(6001, '{"words": 20, "letters": 100, "stage": 2}', 60,
                                         '{"max_lps": 10, "stage_words": 15}'), 'score', '점수가 글자 x 10 x 단계 x 3 넘음');
select is(private.arcade_check_word_rain(10, '{"words": 30, "letters": 20, "stage": 1}', 60,
                                         '{"max_lps": 10, "stage_words": 15}'), 'letters', '단어가 글자보다 많음');
select is(private.arcade_check_word_rain(10, '{"words": "x", "letters": 20, "stage": 1}', 60,
                                         '{"max_lps": 10, "stage_words": 15}'), 'counts', '횟수 모양이 틀림');

-- ---------- 판 시작·끝 (Arc1) ----------
select set_config('request.jwt.claims', '{"sub":"a1500000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.arcade_start('nope') $$, 'P0001', 'arcade_game_invalid', '모르는 게임은 거절');
select throws_ok($$ select public.arcade_start(null) $$, 'P0001', 'arcade_game_invalid', '게임 없음 거절');
select ok(public.arcade_start('word_rain') ?& array['run_id', 'started_at'], '판을 시작하면 번호와 시각');
select ok(set_config('arc.r1', public.arcade_start('word_rain') ->> 'run_id', true) is not null, '판 r1');
select ok(set_config('arc.r2', public.arcade_start('word_rain') ->> 'run_id', true) is not null, '판 r2');
select ok(set_config('arc.r3', public.arcade_start('word_rain') ->> 'run_id', true) is not null, '판 r3');
select ok(set_config('arc.r4', public.arcade_start('word_rain') ->> 'run_id', true) is not null, '판 r4');
reset role;
select is((select started_at from public.arcade_runs where id = current_setting('arc.r1')::bigint), now(),
          '시작 시각은 서버 시각');
update public.arcade_runs set started_at = now() - interval '60 seconds'
 where id in (current_setting('arc.r1')::bigint, current_setting('arc.r3')::bigint);
update public.arcade_runs set started_at = now() - interval '9 seconds' where id = current_setting('arc.r2')::bigint;
update public.arcade_runs set started_at = now() - interval '3 hours' where id = current_setting('arc.r4')::bigint;

-- 남의 판 (Arc2 가 Arc1 의 r2 를 끝내려 함)
select set_config('request.jwt.claims', '{"sub":"b1500000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.arcade_finish(current_setting('arc.r2')::bigint, 600, '{"words": 5, "letters": 60, "stage": 1}') $$,
                 'P0001', 'arcade_run_invalid', '남의 판은 끝내지 못함');
reset role;

select set_config('request.jwt.claims', '{"sub":"a1500000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select ok(set_config('arc.f1', public.arcade_finish(current_setting('arc.r1')::bigint, 1700,
                                                    '{"words": 20, "letters": 100, "stage": 2}')::text, true) is not null,
          '판 r1 끝냄');
select is(current_setting('arc.f1')::jsonb ->> 'status', 'done', '정상 판은 done');
select is(current_setting('arc.f1')::jsonb ->> 'gems', '0', '판 보석은 늘 0 (예전: floor(1700 / 500))');
select is(current_setting('arc.f1')::jsonb ->> 'score', '1700', '점수');
select is(current_setting('arc.f1')::jsonb ->> 'best', '1700', '이번 주 내 최고');
select is(current_setting('arc.f1')::jsonb ->> 'rank', '1', '이번 주 내 등수');
select is(current_setting('arc.f1')::jsonb ->> 'cap_left', '0', '남은 상한도 늘 0');
select throws_ok($$ select public.arcade_finish(current_setting('arc.r1')::bigint, 1700, '{"words": 20, "letters": 100, "stage": 2}') $$,
                 'P0001', 'arcade_run_invalid', '같은 판을 두 번 끝내지 못함');
select ok(set_config('arc.f2', public.arcade_finish(current_setting('arc.r2')::bigint, 600,
                                                    '{"words": 5, "letters": 60, "stage": 1}')::text, true) is not null,
          '9초 판 끝냄');
select is(current_setting('arc.f2')::jsonb ->> 'gems', '0', '10초보다 짧은 판은 보석 0');
select is(current_setting('arc.f2')::jsonb ->> 'status', 'done', '짧은 판도 done (순위에는 들어감)');
select is(current_setting('arc.f2')::jsonb ->> 'cap_left', '0', '짧은 판도 남은 상한 0');
select ok(set_config('arc.f3', public.arcade_finish(current_setting('arc.r3')::bigint, 100000,
                                                    '{"words": 10, "letters": 100, "stage": 1}')::text, true) is not null,
          '부풀린 판 끝냄');
select is(current_setting('arc.f3')::jsonb ->> 'status', 'rejected', '글자 수 대비 점수가 너무 크면 rejected');
select is(current_setting('arc.f3')::jsonb ->> 'gems', '0', 'rejected 는 보석 0');
select is(current_setting('arc.f3')::jsonb ->> 'best', '1700', 'rejected 판은 최고 기록이 아님');
select throws_ok($$ select public.arcade_finish(current_setting('arc.r4')::bigint, 100, '{"words": 1, "letters": 10, "stage": 1}') $$,
                 'P0001', 'arcade_run_invalid', '2시간 지난 판은 끝내지 못함');
select ok(public.arcade_start('word_rain') ? 'run_id', '다시 시작하면 2시간 지난 열린 판을 정리함');
reset role;
-- 확인 함수가 없는 게임의 열린 판 (설정·서버에서 빠진 게임)
with i as (insert into public.arcade_runs (user_id, game, started_at, week)
           values ('a1500000-0000-0000-0000-00000000000a', 'ghost', now() - interval '60 seconds', pg_temp.wk(0)) returning id)
select set_config('arc.rg', id::text, true) from i;
set local role authenticated;
select throws_ok($$ select public.arcade_finish(current_setting('arc.rg')::bigint, 100, '{"words": 1, "letters": 10, "stage": 1}') $$,
                 'P0001', 'arcade_run_invalid', '모르는 게임의 판은 끝내지 못함');
reset role;
select is((select status from public.arcade_runs where id = current_setting('arc.rg')::bigint), 'open', '모르는 게임 판은 그대로');
select is((select reason from public.arcade_runs where id = current_setting('arc.r3')::bigint), 'score', 'rejected 이유를 남김');
select is((select status from public.arcade_runs where id = current_setting('arc.r4')::bigint), 'void', '2시간 지난 판은 void');
select is((select gems from public.arcade_daily where user_id = 'a1500000-0000-0000-0000-00000000000a' and day = private.kst_today()),
          null::int, '하루 표에 줄을 만들지 않음 (판 보석 없음)');

-- ---------- 하루 상한 (Arc2: 오늘 이미 28개) ----------
insert into public.arcade_daily (user_id, day, game, gems) values ('b1500000-0000-0000-0000-00000000000b', private.kst_today(), 'word_rain', 28);
select set_config('request.jwt.claims', '{"sub":"b1500000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select ok(set_config('arc.r5', public.arcade_start('word_rain') ->> 'run_id', true) is not null, '판 r5');
reset role;
update public.arcade_runs set started_at = now() - interval '60 seconds' where id = current_setting('arc.r5')::bigint;
set local role authenticated;
select ok(set_config('arc.f5', public.arcade_finish(current_setting('arc.r5')::bigint, 1500,
                                                    '{"words": 20, "letters": 100, "stage": 2}')::text, true) is not null,
          '판 r5 끝냄');
select is(current_setting('arc.f5')::jsonb ->> 'gems', '0', '28개 받은 날 1500점도 0개 (판 보석 없음)');
select is(current_setting('arc.f5')::jsonb ->> 'cap_left', '0', '남은 상한 0');
reset role;
select is((select gems from public.arcade_daily where user_id = 'b1500000-0000-0000-0000-00000000000b' and day = private.kst_today()),
          28, '하루 표는 그대로 (더하지 않음)');

-- ---------- 자정 넘김 (Arc6: 어제 28개, 시작은 어제 23:59 KST 쪽) ----------
-- 끝난 날(오늘)의 상한에 들어가야 함. 2시간 지나면 void 이므로 시작 시각은 (어제 23:59 KST)와 (지금 - 1시간 59분) 중 늦은 것:
-- 지금이 0시~1시 59분 KST 면 실제로 자정을 넘긴 판, 그 밖에는 오늘 시작한 판.
-- 부분 확인: 테스트 안의 now() 는 고정이라 자정을 넘긴 판은 이 테스트를 KST 0시~1시 59분에 돌릴 때만 만들어짐.
-- 그 밖의 시각에는 "어제 칸이 차 있어도 오늘 칸에 들어감"(하루 = 끝낸 때의 kst_today)만 확인함.
insert into public.arcade_daily (user_id, day, game, gems) values ('f1500000-0000-0000-0000-00000000000f', private.kst_today() - 1, 'word_rain', 28);
select set_config('request.jwt.claims', '{"sub":"f1500000-0000-0000-0000-00000000000f","role":"authenticated"}', true);
set local role authenticated;
select ok(set_config('arc.r6', public.arcade_start('word_rain') ->> 'run_id', true) is not null, '판 r6');
reset role;
update public.arcade_runs
   set started_at = greatest((private.kst_today()::timestamp at time zone 'Asia/Seoul') - interval '1 minute',
                             now() - interval '119 minutes')
 where id = current_setting('arc.r6')::bigint;
set local role authenticated;
select is(public.arcade_finish(current_setting('arc.r6')::bigint, 1500, '{"words": 20, "letters": 100, "stage": 2}') ->> 'gems',
          '0', '자정을 넘긴 판도 보석 0');
reset role;
select is((select gems from public.arcade_daily where user_id = 'f1500000-0000-0000-0000-00000000000f' and day = private.kst_today()),
          null::int, '오늘 칸을 만들지 않음');
select is((select gems from public.arcade_daily where user_id = 'f1500000-0000-0000-0000-00000000000f' and day = private.kst_today() - 1),
          28, '어제 칸은 그대로');

-- ---------- 너무 많이 시작 (Arc5: 1시간 안에 한 게임을 60번) ----------
insert into public.arcade_runs (user_id, game, started_at, week, status)
select 'e1500000-0000-0000-0000-00000000000e', 'word_rain', now() - interval '10 minutes', pg_temp.wk(0), 'void'
  from generate_series(1, 60);
select set_config('request.jwt.claims', '{"sub":"e1500000-0000-0000-0000-00000000000e","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.arcade_start('word_rain') $$, 'P0001', 'arcade_busy', '1시간 안에 한 게임을 60번 시작했으면 거절');
reset role;

-- ---------- 이번 주 순위 ----------
-- 같은 1500점: Arc2 가 Arc6 보다 먼저 냄
update public.arcade_runs set ended_at = now() - interval '5 seconds' where id = current_setting('arc.r5')::bigint;
-- 순위에서 빠질 사람들의 높은 점수
insert into public.arcade_runs (user_id, game, started_at, ended_at, score, week, status) values
  ('c1500000-0000-0000-0000-00000000000c', 'word_rain', now() - interval '1 minute', now(), 9000, pg_temp.wk(0), 'done'),
  ('d1500000-0000-0000-0000-00000000000d', 'word_rain', now() - interval '1 minute', now(), 9000, pg_temp.wk(0), 'done'),
  ('e1500000-0000-0000-0000-00000000000e', 'word_rain', now() - interval '1 minute', now(), 9000, pg_temp.wk(0), 'done');

select set_config('request.jwt.claims', '{"sub":"a1500000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select ok(set_config('arc.b1', public.arcade_board('word_rain')::text, true) is not null, '순위 읽음');
select is((current_setting('arc.b1')::jsonb ->> 'week')::date, current_setting('arc.w0')::date, '이번 주 시작일 (월요일, KST)');
select is(jsonb_array_length(current_setting('arc.b1')::jsonb -> 'top'), 3, '의심·dev·비공개는 빠짐, rejected 판도 빠짐');
select is((current_setting('arc.b1')::jsonb -> 'top' -> 0) - 'at', '{"rank": 1, "nickname": "Arc1", "score": 1700}'::jsonb, '1등');
select is((current_setting('arc.b1')::jsonb -> 'top' -> 1) - 'at', '{"rank": 2, "nickname": "Arc2", "score": 1500}'::jsonb,
          '같은 점수는 같은 등수, 먼저 낸 사람이 위');
select is((current_setting('arc.b1')::jsonb -> 'top' -> 2) - 'at', '{"rank": 2, "nickname": "Arc6", "score": 1500}'::jsonb,
          '같은 점수 두 번째');
select is(current_setting('arc.b1')::jsonb -> 'me', '{"best": 1700, "rank": 1}'::jsonb, '내 최고와 등수');
select is(current_setting('arc.b1')::jsonb -> 'last', 'null'::jsonb, '지난 주 판이 없으면 last 는 null');
select throws_ok($$ select public.arcade_board('nope') $$, 'P0001', 'arcade_game_invalid', '모르는 게임 순위는 거절');
reset role;

-- ---------- 관리 RPC: 관리자가 아니면 not_admin ----------
select set_config('request.jwt.claims', '{"sub":"a1500000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.admin_arcade_config('{"gem_score": 100}') $$, 'P0001', 'not_admin', '일반 사용자는 설정을 못 바꿈');
select throws_ok($$ select public.admin_arcade_top('word_rain') $$, 'P0001', 'not_admin', '일반 사용자는 상위 판을 못 봄');
select throws_ok($$ select public.admin_arcade_void(current_setting('arc.r1')::bigint) $$, 'P0001', 'not_admin',
                 '일반 사용자는 판을 무효로 못 함');
reset role;

-- ---------- 관리: 상위 판과 무효 ----------
select set_config('request.jwt.claims', '{"sub":"a1500000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
set local role authenticated;
select is((public.admin_arcade_top('word_rain') -> 0) - 'at',
          jsonb_build_object('run_id', current_setting('arc.r1')::bigint, 'nickname', 'Arc1', 'score', 1700, 'seconds', 60),
          '이번 주 상위 판 (순위에 오르는 사람만)');
select is(jsonb_array_length(public.admin_arcade_top('word_rain')), 4, '상위 판 목록 (Arc1 두 판, Arc2, Arc6)');
select is(public.admin_arcade_void(current_setting('arc.r1')::bigint), true, '판 무효');
select throws_ok($$ select public.admin_arcade_void(-1) $$, 'P0001', 'arcade_run_invalid', '없는 판은 무효로 못 함');
reset role;
select is((select detail ->> 'run_id' from public.admin_log where action = 'arcade_void' order by id desc limit 1),
          current_setting('arc.r1'), '무효는 관리 기록에 남음');

select set_config('request.jwt.claims', '{"sub":"a1500000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select is(public.arcade_board('word_rain') -> 'top' -> 0 ->> 'nickname', 'Arc2', '무효로 한 판은 순위에서 빠짐');
select is(public.arcade_board('word_rain') -> 'me', '{"best": 600, "rank": 3}'::jsonb, '내 다음 최고 판으로 매김');
reset role;

-- ---------- 지난 주 정산과 우편함 ----------
insert into public.arcade_runs (user_id, game, started_at, ended_at, score, week, status) values
  -- 지난 주: Arc1 3000, 의심 Arc3 5000, dev Arc4 6000, 비공개 Arc5 7000 → Arc1 이 1등
  ('a1500000-0000-0000-0000-00000000000a', 'word_rain', pg_temp.wk(1) + interval '1 day', pg_temp.wk(1) + interval '1 day 1 minute', 3000, pg_temp.wk(1), 'done'),
  ('c1500000-0000-0000-0000-00000000000c', 'word_rain', pg_temp.wk(1) + interval '1 day', pg_temp.wk(1) + interval '1 day 1 minute', 5000, pg_temp.wk(1), 'done'),
  ('d1500000-0000-0000-0000-00000000000d', 'word_rain', pg_temp.wk(1) + interval '1 day', pg_temp.wk(1) + interval '1 day 1 minute', 6000, pg_temp.wk(1), 'done'),
  ('e1500000-0000-0000-0000-00000000000e', 'word_rain', pg_temp.wk(1) + interval '1 day', pg_temp.wk(1) + interval '1 day 1 minute', 7000, pg_temp.wk(1), 'done'),
  -- 2주 전: Arc1·Arc2 동점 2000, Arc6 1000 → 둘 다 1등, Arc6 은 3등
  ('a1500000-0000-0000-0000-00000000000a', 'word_rain', pg_temp.wk(2) + interval '2 day', pg_temp.wk(2) + interval '2 day 1 minute', 2000, pg_temp.wk(2), 'done'),
  ('b1500000-0000-0000-0000-00000000000b', 'word_rain', pg_temp.wk(2) + interval '1 day', pg_temp.wk(2) + interval '1 day 1 minute', 2000, pg_temp.wk(2), 'done'),
  ('f1500000-0000-0000-0000-00000000000f', 'word_rain', pg_temp.wk(2) + interval '1 day', pg_temp.wk(2) + interval '1 day 1 minute', 1000, pg_temp.wk(2), 'done'),
  -- 3주 전: rejected·void 판만 → 1등 없음
  ('a1500000-0000-0000-0000-00000000000a', 'word_rain', pg_temp.wk(3) + interval '1 day', pg_temp.wk(3) + interval '1 day 1 minute', 9000, pg_temp.wk(3), 'rejected'),
  ('b1500000-0000-0000-0000-00000000000b', 'word_rain', pg_temp.wk(3) + interval '1 day', pg_temp.wk(3) + interval '1 day 1 minute', 9000, pg_temp.wk(3), 'void');
select is((select count(*)::int from public.arcade_inbox), 0, '읽기 전에는 정산하지 않음 (크론 없음)');

select set_config('request.jwt.claims', '{"sub":"a1500000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select is(public.arcade_board('word_rain') -> 'last', '{"nickname": "Arc1", "score": 3000}'::jsonb,
          '지난 주 1등 (의심·dev·비공개는 빼고 다음 사람)');
reset role;
select is((select array_agg(user_id::text order by user_id) from public.arcade_inbox where week = pg_temp.wk(1)),
          array['a1500000-0000-0000-0000-00000000000a'], '지난 주 1등만 우편함');
select is((select array_agg(user_id::text order by user_id) from public.arcade_inbox where week = pg_temp.wk(2)),
          array['a1500000-0000-0000-0000-00000000000a', 'b1500000-0000-0000-0000-00000000000b', 'f1500000-0000-0000-0000-00000000000f'],
          '동점 1등은 둘 다 우편함, 그다음은 3등 (2등 없음)');
select is((select count(*)::int from public.arcade_inbox where week = pg_temp.wk(3)), 0, 'done 판이 없는 주는 우편함 없음');
select is((select count(*)::int from public.arcade_inbox where week = pg_temp.wk(4)), 0, '판 없는 주는 우편함 없음');
select is((select array_agg(distinct gems) from public.arcade_inbox where rank = 1), array[50], '1등 보상은 설정의 weekly_bonus');

select set_config('request.jwt.claims', '{"sub":"b1500000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select ok(public.arcade_board('word_rain') ? 'top', '다른 사람이 다시 읽음');
select is(jsonb_array_length(public.arcade_inbox()), 1, 'Arc2 우편함 하나 (정산을 두 번 해도)');
reset role;
select is((select count(*)::int from public.arcade_inbox), 4, '두 번 읽어도 우편함은 그대로');
select is((select count(*)::int from public.arcade_weeks where week = pg_temp.wk(1)), 1, '정산함 표시는 주마다 하나');
-- 정산한 뒤 가장 늦게 정산한 주(지난 주)보다 앞의 주에 들어온 done 판은 다시 보지 않음
insert into public.arcade_runs (user_id, game, started_at, ended_at, score, week, status) values
  ('f1500000-0000-0000-0000-00000000000f', 'word_rain', pg_temp.wk(5) + interval '1 day', pg_temp.wk(5) + interval '1 day 1 minute', 4000, pg_temp.wk(5), 'done');
select set_config('request.jwt.claims', '{"sub":"f1500000-0000-0000-0000-00000000000f","role":"authenticated"}', true),
       set_config('arc.w5', pg_temp.wk(5)::text, true);
set local role authenticated;
select is((select count(*)::int from jsonb_array_elements(public.arcade_inbox()) e
            where (e ->> 'week')::date = current_setting('arc.w5')::date), 0,
          '가장 늦게 정산한 주보다 앞의 주는 정산하지 않음');
reset role;
select is((select count(*)::int from public.arcade_weeks where week = pg_temp.wk(5)), 0, '앞의 주는 정산 표시도 없음');
select is((select count(*)::int from public.arcade_weeks), 2, '정산한 주는 판이 있던 두 주뿐');

select ok(set_config('arc.ids', (select array_agg(id)::text from public.arcade_inbox
                                    where user_id = 'a1500000-0000-0000-0000-00000000000a'), true) is not null, 'Arc1 보상 번호');
select set_config('request.jwt.claims', '{"sub":"b1500000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select is(public.arcade_claim(current_setting('arc.ids')::bigint[]), 0, '남의 보상은 받음 표시 못 함');
reset role;

select set_config('request.jwt.claims', '{"sub":"a1500000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select is((select array_agg(e ->> 'week' order by e ->> 'week') from jsonb_array_elements(public.arcade_inbox()) e),
          array[current_setting('arc.w2'), current_setting('arc.w1')], '내 우편함: 받지 않은 보상');
select ok(public.arcade_inbox() -> 0 ?& array['id', 'game', 'week', 'gems'], '우편함 칸');
select is(public.arcade_claim((select array_agg((e ->> 'id')::bigint) from jsonb_array_elements(public.arcade_inbox()) e)),
          2, '받음 표시한 수');
select is(public.arcade_inbox(), '[]'::jsonb, '받은 뒤 우편함은 비어 있음');
select is(public.arcade_claim(current_setting('arc.ids')::bigint[]), 0, '이미 받은 것은 다시 세지 않음');
reset role;

-- ---------- 관리: 설정 바꾸기 ----------
update mark set v = pg_temp.head();
select set_config('request.jwt.claims', '{"sub":"a1500000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
set local role authenticated;
select is(public.admin_arcade_config('{"gem_score": 400, "games": {"word_rain": {"max_lps": 12.5}}}'),
          '{"gem_score": 500, "daily_cap": 0, "weekly_bonus": 50, "weekly_bonus_2": 30, "weekly_bonus_3": 15, "min_seconds": 10,
            "games": {"word_rain": {"max_lps": 12.5, "stage_words": 15}, "whack": {"max_cps": 8}, "night_farm": {"max_kps": 8}, "day_field": {"swarm_kps": 40}, "garden": {"max_dps": 2}, "crate": {"max_bps": 2}}}'::jsonb,
          '준 칸만 바꾸고 바뀐 설정 전체를 돌려줌 (gem_score 는 무시)');
select is(public.admin_arcade_config('{"gem_score": 0}') ->> 'gem_score', '500', '판 보석 칸 gem_score 는 범위 밖이어도 무시');
select is(public.admin_arcade_config('{"daily_cap": 25}') ->> 'daily_cap', '0', 'daily_cap 은 늘 0 (예전 관리 창이 되살리지 못함)');
select throws_ok($$ select public.admin_arcade_config('{"speed": 1}') $$, 'P0001', 'arcade_config_invalid', '모르는 칸 거절');
select throws_ok($$ select public.admin_arcade_config('{"games": {"nope": {"max_lps": 3}}}') $$, 'P0001', 'arcade_config_invalid',
                 '모르는 게임 거절');
select throws_ok($$ select public.admin_arcade_config('{"games": {"word_rain": {"max_lps": "x"}}}') $$, 'P0001',
                 'arcade_config_invalid', '숫자가 아니면 거절');
select throws_ok($$ select public.admin_arcade_config('[1]') $$, 'P0001', 'arcade_config_invalid', '객체가 아니면 거절');
select is(public.admin_arcade_config('{"games": {"day_field": {"swarm_kps": 200}}}') #>> '{games,day_field,swarm_kps}', '200', 'day_field 초당 처치는 서버에서 200까지');
select throws_ok($$ select public.admin_arcade_config('{"games": {"day_field": {"swarm_kps": 201}}}') $$, 'P0001', 'arcade_config_invalid',
                 'day_field 초당 처치 200 초과 거절');
select is(public.admin_arcade_config('{"games": {"day_field": {"swarm_kps": 40}}}') #>> '{games,day_field,swarm_kps}', '40', 'day_field 초당 처치를 기본값으로 되돌림');
reset role;
select ok(pg_temp.head() > (select v from mark), '오락실 설정을 바꾸면 정책 번호가 오름');
set local role anon;
select is(public.arcade_config() #>> '{games,word_rain,max_lps}', '12.5', '바뀐 설정을 누구나 읽음');
reset role;
update public.app_config set value = 'not json' where key = 'arcade';
set local role anon;
select is(public.arcade_config() ->> 'gem_score', '500', '설정이 깨지면 기본값');
reset role;
update public.app_config set value = '{"gem_score": -1, "daily_cap": 5, "games": {"word_rain": {"stage_words": 0}}}' where key = 'arcade';
set local role anon;
select is(public.arcade_config(),
          '{"gem_score": 500, "daily_cap": 5, "weekly_bonus": 50, "weekly_bonus_2": 30, "weekly_bonus_3": 15, "min_seconds": 10,
            "games": {"word_rain": {"max_lps": 10, "stage_words": 15}, "whack": {"max_cps": 8}, "night_farm": {"max_kps": 8}, "day_field": {"swarm_kps": 40}, "garden": {"max_dps": 2}, "crate": {"max_bps": 2}}}'::jsonb,
          '이상한 칸만 기본값');
reset role;

-- ---------- app_config 값 길이: 'arcade' 만 4096자 ----------
select lives_ok($$ update public.app_config set value = '{"gem_score": 450, "pad": "' || repeat('x', 1000) || '"}'
                    where key = 'arcade' $$, 'arcade 설정은 256자를 넘어도 됨');
select is(public.arcade_config() ->> 'gem_score', '450', '긴 설정도 읽음 (모르는 칸은 버림)');
select throws_ok($$ update public.app_config set value = repeat('x', 4097) where key = 'arcade' $$,
                 '23514', null, 'arcade 설정도 4096자는 넘지 못함');
select throws_ok($$ insert into public.app_config (key, value) values ('arcade_len_test', repeat('x', 257)) $$,
                 '23514', null, '다른 키는 그대로 256자까지');
select lives_ok($$ insert into public.app_config (key, value) values ('arcade_len_test', repeat('x', 256)) $$,
                '다른 키 256자는 됨');

select * from finish();
rollback;
