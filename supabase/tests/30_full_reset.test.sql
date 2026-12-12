-- 관리자 전체 초기화 (20270101000000_full_reset.sql, 이슈 #219): 권한·확인 문구·버전 검사, 서버 기록을 새 농장으로,
-- 지울 것과 남길 것, 환영 우편을 초기화마다 새로 한 통, 최소 버전, 예전 새 시즌 시작 함수는 없음.
-- 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(30);
delete from public.app_config where key = 'min_app_version';

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a2900000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a29@test.local', now(), now()),
  ('b2900000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b29@test.local', now(), now()),
  ('c2900000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c29@test.local', now(), now()),
  ('d2900000-0000-0000-0000-00000000000d', 'authenticated', 'authenticated', 'd29@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a2900000-0000-0000-0000-00000000000a', 'Reset29', 'admin'),
  ('b2900000-0000-0000-0000-00000000000b', 'Player29', 'user'),
  ('c2900000-0000-0000-0000-00000000000c', 'Friend29', 'user');
insert into public.saves (user_id, farm, level, total, device_id, device_name) values
  ('b2900000-0000-0000-0000-00000000000b', '{"coins": 5, "animals": {"cat": 1}, "prestige": {"n": 2}}', 9, 4000,
   'pc-1', '내 컴퓨터'),
  ('c2900000-0000-0000-0000-00000000000c', '{"coins": 7}', 3, 300, null, null);
insert into public.press_inbox (user_id, device_id, presses) values ('b2900000-0000-0000-0000-00000000000b', 'phone', 12);
insert into public.showcase (user_id, crop) values ('b2900000-0000-0000-0000-00000000000b', '데이지');
insert into public.arcade_daily (user_id, day, game, gems) values
  ('b2900000-0000-0000-0000-00000000000b', private.kst_today(), 'word_rain', 5);
insert into public.friendships (requester, addressee, status) values
  ('b2900000-0000-0000-0000-00000000000b', 'c2900000-0000-0000-0000-00000000000c', 'accepted');
insert into public.game_log (user_id, cid, at, kind, data) values
  ('b2900000-0000-0000-0000-00000000000b', gen_random_uuid(), now(), 'sell', '{}');
insert into public.mail (title, gems, created_by) values ('점검 보상 29', 5, 'a2900000-0000-0000-0000-00000000000a');
select set_config('reset.old_welcome', (select mail_id::text from private.mail_welcome order by mail_id desc limit 1), true);
select set_config('reset.old_season', private.season_now()::text, true);

-- ---------- 함수 ----------
select has_function('public', 'admin_full_reset', array['text', 'text'], '전체 초기화 함수');
select hasnt_function('public', 'admin_start_season', array['text', 'text', 'text'], '예전 새 시즌 시작은 없앰');

-- ---------- 권한·검사 ----------
select set_config('request.jwt.claims', '{"sub":"b2900000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.admin_full_reset('전체 초기화', '2.8.0') $$, 'P0001', 'not_admin',
                 '일반 사용자는 초기화를 못 함');
reset role;
set local role anon;
select throws_ok($$ select public.admin_full_reset('전체 초기화', '2.8.0') $$, '42501', null,
                 '로그인하지 않으면 부르지도 못함');
reset role;

select set_config('request.jwt.claims', '{"sub":"a2900000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.admin_full_reset('전체초기화', '2.8.0') $$, 'P0001', 'reset_confirm_mismatch',
                 '확인 문구가 다르면 거절');
select throws_ok($$ select public.admin_full_reset(null, '2.8.0') $$, 'P0001', 'reset_confirm_mismatch',
                 '확인 문구가 없으면 거절');
select throws_ok($$ select public.admin_full_reset('전체 초기화', 'abc') $$, 'P0001', 'version_invalid',
                 '최소 버전이 버전 모양이어야 함');
reset role;
select is((select count(*)::int from public.saves where total > 0
            and user_id in ('b2900000-0000-0000-0000-00000000000b', 'c2900000-0000-0000-0000-00000000000c')), 2,
          '거절하면 아무것도 바뀌지 않음');
set local role authenticated;

-- ---------- 초기화 ----------
select set_config('reset.result', public.admin_full_reset('  전체 초기화 ', '2.14.0')::text, true);
reset role;
select is((current_setting('reset.result')::jsonb ->> 'season')::int, current_setting('reset.old_season')::int + 1,
          '초기화 번호가 하나 오름');
select is(private.season_now(), current_setting('reset.old_season')::int + 1, '지금 번호도 새 번호');
select is((select name from public.seasons where id = private.season_now()), '초기화 ' || private.season_now(),
          '이름은 초기화 N');
select is((current_setting('reset.result')::jsonb ->> 'saves')::int, (select count(*)::int from public.saves),
          '모든 서버 기록을 바꿈');

-- 서버 기록: 새 농장
select is((select farm from public.saves where user_id = 'b2900000-0000-0000-0000-00000000000b'),
          jsonb_build_object('season', private.season_now()), '농장은 {"season": N} 만 (앱이 새 농장으로 읽음)');
select results_eq($$ select total, level, season, device_id, device_name, absorbed, absorbed_gems from public.saves
                      where user_id = 'b2900000-0000-0000-0000-00000000000b' $$,
                  $$ select 0::bigint, 1, private.season_now(), null::text, null::text, '{}'::jsonb, '{}'::jsonb $$,
                  '총 횟수 0, 레벨 1, 새 번호, 주 기기 없음');
select is((select count(*)::int from public.season_archive
            where season = current_setting('reset.old_season')::int
              and user_id in ('b2900000-0000-0000-0000-00000000000b', 'c2900000-0000-0000-0000-00000000000c')), 2,
          '지난 기록은 보관');
select is((select total from public.season_archive where season = current_setting('reset.old_season')::int
            and user_id = 'b2900000-0000-0000-0000-00000000000b'), 4000::bigint, '보관한 기록은 초기화 전 그대로');

-- 지운 것
select is((select count(*)::int from public.stats), 0, '순위 요약을 지움');
select is((select count(*)::int from public.stats_daily), 0, '기간 순위를 지움');
select is((select count(*)::int from public.press_inbox), 0, '같이 치기 우편함을 지움');
select is((select count(*)::int from public.showcase), 0, '대표를 지움');
select is((select count(*)::int from public.arcade_daily), 0, '오락실 하루 기록을 지움');
select is((select count(*)::int from public.mail where title = '점검 보상 29'), 0, '운영 우편을 모두 지움');
select is((select count(*)::int from public.mail where id = current_setting('reset.old_welcome')::bigint), 0,
          '지난 환영 우편도 지움');

-- 남긴 것
select is((select count(*)::int from public.profiles where nickname in ('Reset29', 'Player29', 'Friend29')), 3,
          '프로필(닉네임·권한)은 남음');
select is((select count(*)::int from public.friendships where requester = 'b2900000-0000-0000-0000-00000000000b'), 1,
          '친구는 남음');
select is((select count(*)::int from public.game_log where user_id = 'b2900000-0000-0000-0000-00000000000b'), 1,
          '플레이 기록은 남음');

-- 환영 우편: 새로 한 통, 지금 프로필이 있는 모든 계정에게
select set_config('reset.welcome', (select mail_id::text from private.mail_welcome order by mail_id desc limit 1), true);
select is((select count(*)::int from public.mail_box where mail_id = current_setting('reset.welcome')::bigint),
          (select count(*)::int from public.profiles), '새 환영 우편은 프로필이 있는 모든 계정에게');
select is((select items from public.mail where id = current_setting('reset.welcome')::bigint),
          '[{"kind": "animal", "id": "snail", "n": 1}]'::jsonb, '달팽이 1마리 그대로');

-- 최소 버전
select is((select value from public.app_config where key = 'min_app_version'), '2.14.0', '최소 버전을 올림');

-- 초기화 뒤 새 프로필도 환영 우편을 한 번 받음
insert into public.profiles (user_id, nickname) values ('d2900000-0000-0000-0000-00000000000d', 'Late29');
select is((select count(*)::int from public.mail_box where user_id = 'd2900000-0000-0000-0000-00000000000d'), 1,
          '초기화 뒤 새로 만든 프로필도 환영 우편 한 통');

select * from finish();
rollback;
