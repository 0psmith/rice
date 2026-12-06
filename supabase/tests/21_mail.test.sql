-- 운영 우편 (20261222000000_mail.sql, 이슈 #69): 관리자 보내기(닉네임·전체), 받는 사람 확인, 우편함 읽기(운영 + 오락실),
-- 받기(한 번만, 기한), 권한. 실행: npx supabase test db
-- 테스트 안에서 now() 는 늘 같으므로 기한이 지난 우편은 서버 안의 일(postgres)로 직접 넣습니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(37);
delete from public.app_config where key = 'min_app_version';
-- 새 프로필에 넣는 환영 우편(20261226000000_welcome_mail.sql)은 24_welcome_mail 에서 봄: 여기서는 끔
delete from private.mail_welcome;

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a2100000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a21@test.local', now(), now()),
  ('b2100000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b21@test.local', now(), now()),
  ('c2100000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c21@test.local', now(), now()),
  ('a2100000-0000-0000-0000-0000000000ad', 'authenticated', 'authenticated', 'ad21@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a2100000-0000-0000-0000-00000000000a', 'MailA', 'user'),
  ('b2100000-0000-0000-0000-00000000000b', 'MailB', 'user'),
  ('a2100000-0000-0000-0000-0000000000ad', 'MailAdm', 'admin');
-- c 는 닉네임을 정하지 않은 계정 (전체 우편에는 들어감)

-- ---------- 권한 ----------
set local role anon;
select throws_ok($$ select public.mail_inbox() $$, '42501', null, '로그인 안 하면 우편함을 못 읽음');
select throws_ok($$ select public.admin_send_mail('t', '', 1, 0, array['MailA'], false) $$, '42501', null, '로그인 안 하면 못 보냄');
reset role;
select set_config('request.jwt.claims', '{"sub":"a2100000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.admin_send_mail('t', '', 1, 0, array['MailA'], false) $$, 'P0001', 'not_admin', '일반 사용자는 못 보냄');
select throws_ok($$ select public.admin_mail_recipients(array['MailA'], false) $$, 'P0001', 'not_admin', '일반 사용자는 받는 사람 확인도 못 함');
select throws_ok($$ select public.admin_mail_list() $$, 'P0001', 'not_admin', '일반 사용자는 보낸 목록을 못 봄');
select throws_ok($$ select * from public.mail $$, '42501', null, '우편 표는 직접 못 읽음');
select throws_ok($$ select * from public.mail_box $$, '42501', null, '받는 사람 표는 직접 못 읽음');
select throws_ok($$ select private.mail_targets(array['MailA'], false) $$, '42501', null, '도우미 함수는 직접 못 부름');
select is(public.mail_inbox() -> 'mail', '[]'::jsonb, '처음에는 운영 우편이 없음');
select ok(public.mail_inbox() ?& array['now', 'mail', 'arcade'], '우편함에 서버 시각·운영 우편·오락실 칸');
reset role;

-- ---------- 관리자: 확인과 보내기 ----------
select set_config('mail.users', (select count(*)::text from auth.users), true);
select set_config('request.jwt.claims', '{"sub":"a2100000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
set local role authenticated;
select is(public.admin_mail_recipients(array[' mailA ', 'MAILA', 'Nobody', 'MailB', ''], false),
          '{"count": 2, "missing": ["Nobody"]}'::jsonb, '닉네임은 공백·대소문자를 무시하고 한 번만, 모르는 닉네임을 알려 줌');
select is((public.admin_mail_recipients(null, true) ->> 'count')::int, current_setting('mail.users')::int,
          '전체면 지금 있는 모든 계정 (닉네임 없는 계정 포함)');
select throws_ok($$ select public.admin_mail_recipients(array[]::text[], false) $$, 'P0001', 'mail_to_invalid', '받는 사람이 없으면 거절');
select throws_ok($$ select public.admin_send_mail('사과', '', 10, 0, array['MailA', 'Nobody'], false) $$, 'P0001',
                 'mail_unknown_nickname', '모르는 닉네임이 있으면 아무에게도 보내지 않음');
select throws_ok($$ select public.admin_send_mail('', '', 10, 0, array['MailA'], false) $$, 'P0001', 'mail_invalid', '제목이 비면 거절');
select throws_ok($$ select public.admin_send_mail(repeat('가', 41), '', 10, 0, array['MailA'], false) $$, 'P0001', 'mail_invalid',
                 '제목 40자 넘으면 거절');
select throws_ok($$ select public.admin_send_mail('t', repeat('가', 501), 10, 0, array['MailA'], false) $$, 'P0001', 'mail_invalid',
                 '글 500자 넘으면 거절');
select throws_ok($$ select public.admin_send_mail('t', '', 1001, 0, array['MailA'], false) $$, 'P0001', 'mail_invalid', '보석 1000 넘으면 거절');
select throws_ok($$ select public.admin_send_mail('t', '', 0, 10000001, array['MailA'], false) $$, 'P0001', 'mail_invalid',
                 '코인 천만 넘으면 거절');
select throws_ok($$ select public.admin_send_mail('t', '', 0, 0, array['MailA'], false, null, '[{"kind": "skin", "id": "Bad Id", "n": 1}]') $$, 'P0001',
                 'mail_invalid', '물건 id 모양이 틀리면 거절');
select throws_ok($$ select public.admin_send_mail('t', '', 0, 0, array['MailA'], false, null, (select jsonb_agg(jsonb_build_object('kind', 'animal', 'id', 'cat', 'n', 1)) from generate_series(1, 21))) $$,
                 'P0001', 'mail_invalid', '물건 20줄 넘으면 거절');
select throws_ok($$ select public.admin_send_mail('t', '', 1, 0, array['MailA'], false, now() + interval '1 minute') $$, 'P0001',
                 'mail_expiry_invalid', '기한이 10분 안쪽이면 거절');
select set_config('mail.one', (public.admin_send_mail(' 점검 보상 ', E'불편을 드려 죄송해요\r\n', 30, 1000, array['MailA', 'mailb'], false,
                                                      now() + interval '7 days',
                                                      '[{"kind": "animal", "id": "cat", "n": 2}, {"kind": "basket", "id": "", "n": 1}]')
                                    ->> 'id'), true);
select is((public.admin_send_mail('공지만', '', 0, 0, null, true) ->> 'recipients')::int, current_setting('mail.users')::int,
          '전체 우편은 보낸 때 있던 계정마다 (보상 0 인 글만 우편도 됨)');
reset role;
select is((select array[title, body] from public.mail where id = current_setting('mail.one')::bigint), array['점검 보상', '불편을 드려 죄송해요'],
          '제목 앞뒤 공백과 글 끝 줄바꿈을 정리해 저장');
select is((select recipients from public.mail where id = current_setting('mail.one')::bigint), 2, '받는 사람 수를 남김');

-- 보낸 뒤에 생긴 계정은 전체 우편을 받지 않음
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('d2100000-0000-0000-0000-00000000000d', 'authenticated', 'authenticated', 'd21@test.local', now(), now());
select is((select count(*)::int from public.mail_box where user_id = 'd2100000-0000-0000-0000-00000000000d'), 0,
          '보낸 뒤에 생긴 계정은 받지 않음');

-- 기한이 지난 우편 (직접 넣음)
insert into public.mail (title, gems, expires_at) values ('지난 우편', 5, now() - interval '1 minute');
insert into public.mail_box (mail_id, user_id)
  select max(id), 'a2100000-0000-0000-0000-00000000000a'::uuid from public.mail where title = '지난 우편';
select set_config('mail.old', (select max(id)::text from public.mail where title = '지난 우편'), true);

-- ---------- 받는 사람 ----------
select set_config('request.jwt.claims', '{"sub":"a2100000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select is(jsonb_array_length(public.mail_inbox() -> 'mail'), 3, 'MailA 우편 셋 (보상·전체·기한 지남)');
select is(public.mail_inbox() -> 'mail' -> 1 -> 'items', '[]'::jsonb, '물건이 없으면 빈 목록');
select is((public.mail_inbox() -> 'mail' -> 2) - 'id' - 'created_at' - 'expires_at',
          '{"title": "점검 보상", "body": "불편을 드려 죄송해요", "gems": 30, "coins": 1000, "items": [{"kind": "animal", "id": "cat", "n": 2}, {"kind": "basket", "id": "", "n": 1}],
            "sender": null, "claimed_at": null}'::jsonb,
          '우편 칸 (최근 것이 위, 관리자가 보낸 우편은 보낸 이 없음)');
select is(public.mail_claim(array[current_setting('mail.one')::bigint, current_setting('mail.one')::bigint]), 1, '받기는 한 번만 셈');
select is(public.mail_claim(array[current_setting('mail.one')::bigint]), 0, '이미 받은 우편은 다시 받지 못함');
select is(public.mail_claim(array[current_setting('mail.old')::bigint]), 0, '기한이 지난 우편은 받지 못함');
select ok(public.mail_inbox() -> 'mail' -> 2 ->> 'claimed_at' is not null, '받은 우편도 남고 받은 때가 생김');
reset role;

select set_config('request.jwt.claims', '{"sub":"b2100000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select is(public.mail_claim(array[current_setting('mail.one')::bigint]), 1, '같은 우편도 받는 사람마다 따로 받음');
reset role;
select set_config('request.jwt.claims', '{"sub":"c2100000-0000-0000-0000-00000000000c","role":"authenticated"}', true);
set local role authenticated;
select is(public.mail_claim(array[current_setting('mail.one')::bigint]), 0, '받는 사람이 아니면 받지 못함');
reset role;

-- ---------- 관리자: 보낸 목록 ----------
select set_config('request.jwt.claims', '{"sub":"a2100000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
set local role authenticated;
select is((select e - 'id' - 'created_at' - 'expires_at' - 'recipients' from jsonb_array_elements(public.admin_mail_list()) e
            where (e ->> 'id')::bigint = current_setting('mail.one')::bigint),
          '{"title": "점검 보상", "body": "불편을 드려 죄송해요", "gems": 30, "coins": 1000, "items": [{"kind": "animal", "id": "cat", "n": 2}, {"kind": "basket", "id": "", "n": 1}],
            "to_all": false, "claimed": 2, "by": "MailAdm"}'::jsonb,
          '보낸 목록에 받은 사람 수와 보낸 관리자');
select throws_ok($$ select public.admin_send_mail('t', '', 0, 0, array['MailA'], false, null, '[{"kind": "car", "id": "x", "n": 1}]') $$,
                 'P0001', 'mail_invalid', '모르는 종류는 거절');
reset role;

select * from finish();
rollback;
