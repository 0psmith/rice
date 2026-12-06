-- 실시간 알림(초인종): publication, 비공개 채널 권한(realtime.messages RLS), Broadcast 트리거. 실행: npx supabase test db
-- 설계: docs/adr/0006-실시간-연결.md. 서버 일은 20261224000000_realtime.sql
-- realtime.messages 는 날짜별 파티션이라 Realtime 이 오늘 파티션을 만들어 두지 않은 DB 에서는 알림 행 검사를 건너뜁니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(23);

-- publication: 초인종 표만, 그 밖의 표는 넣지 않음
select ok(exists (select 1 from pg_publication_tables where pubname = 'supabase_realtime'
                  and schemaname = 'public' and tablename = 'saves'), 'saves 는 supabase_realtime publication 에 있음');
select ok(exists (select 1 from pg_publication_tables where pubname = 'supabase_realtime'
                  and schemaname = 'public' and tablename = 'press_inbox'), 'press_inbox 는 publication 에 있음');
select is((select count(*)::int from pg_publication_tables where pubname = 'supabase_realtime'
           and tablename in ('arcade_inbox', 'mail', 'mail_box', 'policy_head_state', 'profiles', 'stats')), 0,
          '읽기를 열지 않은 표(arcade_inbox, mail, mail_box, policy_head_state)와 남의 줄이 보이는 표는 publication 에 없음');
select is((select relreplident::text from pg_class where oid = 'public.saves'::regclass), 'd',
          'saves 의 replica identity 는 기본 그대로');

-- 표 권한은 넓히지 않음
select ok(not has_table_privilege('anon', 'public.saves', 'select'), 'anon 은 saves 를 읽지 못함 (그대로)');
select ok(not has_table_privilege('authenticated', 'public.arcade_inbox', 'select'),
          'authenticated 는 arcade_inbox 를 직접 읽지 못함 (그대로)');
select ok(not has_table_privilege('authenticated', 'public.policy_head_state', 'select'),
          'authenticated 는 policy_head_state 를 직접 읽지 못함 (그대로)');
select ok(not has_table_privilege('authenticated', 'public.mail_box', 'select'),
          'authenticated 는 mail_box 를 직접 읽지 못함 (그대로)');
select is((select count(*)::int from pg_policy where polrelid = 'public.mail_box'::regclass), 0,
          'mail_box 에 Realtime 용 읽기 정책을 더하지 않음');

-- 정책과 트리거
select policies_are('realtime', 'messages',
                    array['realtime: 내 채널 받기', 'realtime: 내 채널에 Presence 알리기', 'realtime: 정책 채널 받기'],
                    'realtime.messages 의 정책은 이 셋');
select has_trigger('public', 'policy_head_state', 'policy_head_ring', '정책 번호가 바뀌면 알림');
select has_trigger('public', 'arcade_inbox', 'arcade_inbox_ring', '오락실 우편이 생기면 알림');
select has_trigger('public', 'mail_box', 'mail_box_ring', '운영 우편이 생기면 알림');

-- 준비: 두 사용자와 오늘 파티션이 있는지
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a0000000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a@test.local', now(), now()),
  ('b0000000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b@test.local', now(), now());
create temp table rt_ready on commit drop as
  select exists (select 1 from pg_inherits i join pg_class c on c.oid = i.inhrelid
                 where i.inhparent = 'realtime.messages'::regclass
                   and c.relname = 'messages_' || to_char(timezone('utc', now()), 'YYYY_MM_DD')) as ok;
grant select on rt_ready to anon, authenticated;

update public.policy_head_state set version = version + 1 where id = 1;
insert into public.arcade_inbox (user_id, game, week, gems) values
  ('a0000000-0000-0000-0000-00000000000a', 'word_rain', date '2026-11-30', 30);
with m as (insert into public.mail (title, gems) values ('점검 보상', 5) returning id)
insert into public.mail_box (mail_id, user_id) select m.id, 'b0000000-0000-0000-0000-00000000000b' from m;

select case when (select ok from rt_ready)
  then ok(exists (select 1 from realtime.messages where topic = 'policy' and event = 'policy' and private
                  and (payload ->> 'version')::bigint = (select version from public.policy_head_state where id = 1)),
          '정책 번호가 바뀌면 policy 채널에 새 번호 알림')
  else skip('오늘 realtime.messages 파티션이 없음', 1) end;
select case when (select ok from rt_ready)
  then ok(exists (select 1 from realtime.messages where topic = 'user:a0000000-0000-0000-0000-00000000000a'
                  and event = 'mail' and private and payload ->> 'kind' = 'arcade'),
          '우편이 생기면 받는 사람 채널에 mail 알림')
  else skip('오늘 realtime.messages 파티션이 없음', 1) end;
select case when (select ok from rt_ready)
  then ok(exists (select 1 from realtime.messages where topic = 'user:b0000000-0000-0000-0000-00000000000b'
                  and event = 'mail' and private and payload ->> 'kind' = 'ops'),
          '운영 우편이 생기면 받는 사람 채널에 mail 알림')
  else skip('오늘 realtime.messages 파티션이 없음', 1) end;
select is((select gems from public.arcade_inbox where user_id = 'a0000000-0000-0000-0000-00000000000a'), 30,
          '알림 트리거가 있어도 우편은 그대로 들어감');

-- 본인 채널만 받음 (A)
select set_config('request.jwt.claims', '{"sub":"a0000000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
select set_config('realtime.topic', 'user:a0000000-0000-0000-0000-00000000000a', true);
set local role authenticated;
select case when (select ok from rt_ready)
  then ok(exists (select 1 from realtime.messages where event = 'mail'), 'A 는 자기 채널의 알림을 읽음')
  else skip('오늘 realtime.messages 파티션이 없음', 1) end;
reset role;
select set_config('request.jwt.claims', '{"sub":"b0000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select is((select count(*)::int from realtime.messages), 0, 'B 는 A 의 채널(user:A)을 읽지 못함');
select throws_ok($$ insert into realtime.messages (topic, extension, event, payload, private)
                    values ('user:a0000000-0000-0000-0000-00000000000a', 'presence', 'x', '{}', true) $$,
                 '42501', null, 'B 는 A 의 채널에 Presence 를 보내지 못함');
select set_config('realtime.topic', 'user:b0000000-0000-0000-0000-00000000000b', true);
select throws_ok($$ insert into realtime.messages (topic, extension, event, payload, private)
                    values ('user:b0000000-0000-0000-0000-00000000000b', 'broadcast', 'mail', '{}', true) $$,
                 '42501', null, '자기 채널이어도 Broadcast(가짜 초인종)는 보내지 못함');
reset role;

-- 로그인 안 한 앱: policy 채널만
select set_config('request.jwt.claims', '{"role":"anon"}', true);
select set_config('realtime.topic', 'policy', true);
set local role anon;
select case when (select ok from rt_ready)
  then ok(exists (select 1 from realtime.messages where event = 'policy'), 'anon 은 policy 채널 알림을 읽음')
  else skip('오늘 realtime.messages 파티션이 없음', 1) end;
select set_config('realtime.topic', 'user:a0000000-0000-0000-0000-00000000000a', true);
select is((select count(*)::int from realtime.messages), 0, 'anon 은 사용자 채널을 읽지 못함');
reset role;

select * from finish();
rollback;
