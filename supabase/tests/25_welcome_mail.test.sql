-- 환영 우편 (20261226000000_welcome_mail.sql, 이슈 #112): 달팽이 우편 한 통, 새 프로필에 자동으로(한 번만),
-- 우편함의 보낸 이(sender) 칸. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(17);
delete from public.app_config where key = 'min_app_version';

-- ---------- 우편 한 통 ----------
select has_table('private', 'mail_welcome', '환영 우편 목록 표');
select has_trigger('public', 'profiles', 'profiles_welcome_mail', '새 프로필에 환영 우편');
select is((select count(*)::int from private.mail_welcome), 1, '환영 우편은 한 통');
select set_config('welcome.id', (select mail_id::text from private.mail_welcome), true);
select is((select jsonb_build_object('title', title, 'items', items, 'to_all', to_all, 'by', created_by, 'gems', gems,
                                     'coins', coins, 'expires', expires_at)
             from public.mail where id = current_setting('welcome.id')::bigint),
          '{"title": "달팽이 선물", "items": [{"kind": "animal", "id": "snail", "n": 1}], "to_all": true, "by": null,
            "gems": 0, "coins": 0, "expires": null}'::jsonb,
          '달팽이 1마리, 전체, 보낸 관리자 없음(서버), 기한 없음');
select is((select recipients from public.mail where id = current_setting('welcome.id')::bigint),
          (select count(*)::int from public.mail_box where mail_id = current_setting('welcome.id')::bigint),
          '받는 사람 수 = 우편함 줄 수 (마이그레이션 때 프로필이 있던 계정)');
select set_config('welcome.n', (select recipients::text from public.mail where id = current_setting('welcome.id')::bigint), true);

-- ---------- 새 계정: 프로필을 만들 때 받음 ----------
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a2400000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a24@test.local', now(), now()),
  ('b2400000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b24@test.local', now(), now());
select is((select count(*)::int from public.mail_box where user_id = 'a2400000-0000-0000-0000-00000000000a'), 0,
          '프로필(닉네임)이 없으면 아직 받지 않음');

select set_config('request.jwt.claims', '{"sub":"a2400000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ select public.create_profile('Welcome24') $$, '닉네임을 정하면 (create_profile)');
select is(jsonb_array_length(public.mail_inbox() -> 'mail'), 1, '우편함에 환영 우편 하나');
select is((public.mail_inbox() -> 'mail' -> 0) - 'id' - 'created_at' - 'body',
          '{"title": "달팽이 선물", "gems": 0, "coins": 0, "items": [{"kind": "animal", "id": "snail", "n": 1}],
            "sender": "SYSTEM", "expires_at": null, "claimed_at": null}'::jsonb,
          '보낸 이는 SYSTEM');
select is(public.mail_claim(array[current_setting('welcome.id')::bigint]), 1, '받을 수 있음');
select is(public.mail_claim(array[current_setting('welcome.id')::bigint]), 0, '한 번만');
reset role;
select is((select recipients from public.mail where id = current_setting('welcome.id')::bigint),
          current_setting('welcome.n')::int + 1, '받는 사람 수가 하나 늘어남');

-- 프로필을 지웠다 다시 만들어도 두 통이 되지 않음 (받은 기록도 그대로)
delete from public.profiles where user_id = 'a2400000-0000-0000-0000-00000000000a';
insert into public.profiles (user_id, nickname) values ('a2400000-0000-0000-0000-00000000000a', 'Welcome24');
select is((select count(*)::int from public.mail_box where user_id = 'a2400000-0000-0000-0000-00000000000a'
             and claimed_at is not null), 1, '다시 만들어도 한 줄, 받은 표시 그대로');
select is((select recipients from public.mail where id = current_setting('welcome.id')::bigint),
          current_setting('welcome.n')::int + 1, '다시 만들어도 받는 사람 수는 그대로');

-- 관리자가 보낸 우편은 보낸 이 없음
insert into public.mail (title, gems, created_by) values ('점검 보상', 5, 'a2400000-0000-0000-0000-00000000000a');
insert into public.mail_box (mail_id, user_id)
  select max(id), 'a2400000-0000-0000-0000-00000000000a'::uuid from public.mail where title = '점검 보상';
select set_config('request.jwt.claims', '{"sub":"a2400000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select is(public.mail_inbox() -> 'mail' -> 0 -> 'sender', 'null'::jsonb, '관리자가 보낸 우편은 sender null');
select throws_ok($$ select * from private.mail_welcome $$, '42501', null, '환영 우편 목록은 직접 못 읽음');
reset role;

-- 기한이 지난 환영 우편은 새 계정에 넣지 않음
update public.mail set expires_at = now() - interval '1 minute' where id = current_setting('welcome.id')::bigint;
insert into public.profiles (user_id, nickname) values ('b2400000-0000-0000-0000-00000000000b', 'Late24');
select is((select count(*)::int from public.mail_box where user_id = 'b2400000-0000-0000-0000-00000000000b'), 0,
          '기한이 지난 환영 우편은 넣지 않음');

select * from finish();
rollback;
