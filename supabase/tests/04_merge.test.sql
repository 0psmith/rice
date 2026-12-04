-- 계정 합치기(private.merge_accounts / public.admin_merge_accounts). 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(20);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';

-- 주 계정 M(user), 합칠 계정 S(pet_admin, 기록이 더 큼), 친구 X, Y, Z
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('00000000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'm@test.local', now(), now()),
  ('00000000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 's@test.local', now(), now()),
  ('00000000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'x@test.local', now(), now()),
  ('00000000-0000-0000-0000-00000000000d', 'authenticated', 'authenticated', 'y@test.local', now(), now()),
  ('00000000-0000-0000-0000-00000000000e', 'authenticated', 'authenticated', 'z@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('00000000-0000-0000-0000-00000000000a', 'Main', 'user'),
  ('00000000-0000-0000-0000-00000000000b', 'Second', 'pet_admin'),
  ('00000000-0000-0000-0000-00000000000c', 'Xavi', 'user'),
  ('00000000-0000-0000-0000-00000000000d', 'Yuna', 'user'),
  ('00000000-0000-0000-0000-00000000000e', 'Zed', 'user');
insert into public.friendships (requester, addressee, status) values
  ('00000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-00000000000c', 'accepted'),  -- M-X 친구
  ('00000000-0000-0000-0000-00000000000d', '00000000-0000-0000-0000-00000000000a', 'pending'),   -- Y->M 요청
  ('00000000-0000-0000-0000-00000000000b', '00000000-0000-0000-0000-00000000000c', 'accepted'),  -- S-X 친구 (겹침)
  ('00000000-0000-0000-0000-00000000000e', '00000000-0000-0000-0000-00000000000b', 'accepted'),  -- Z-S 친구
  ('00000000-0000-0000-0000-00000000000b', '00000000-0000-0000-0000-00000000000d', 'accepted'),  -- S-Y 친구 (M은 대기 중)
  ('00000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-00000000000b', 'accepted');  -- M-S 서로
insert into public.saves (user_id, farm, level, total) values
  ('00000000-0000-0000-0000-00000000000a', '{"animals": {"cat": 1}}', 2, 300),
  ('00000000-0000-0000-0000-00000000000b', '{"animals": {"dog": 1, "fox": 2}, "skin": "night"}', 9, 50000);
insert into public.pets (id, name, created_by) values ('owl', '부엉이', '00000000-0000-0000-0000-00000000000b');
insert into storage.objects (bucket_id, name, owner, owner_id)
values ('pets', 'owl/owl_walk_32px.gif', '00000000-0000-0000-0000-00000000000b', '00000000-0000-0000-0000-00000000000b');

-- ---------- 권한 ----------
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.admin_merge_accounts('00000000-0000-0000-0000-00000000000a',
                   '00000000-0000-0000-0000-00000000000b', 'secondary') $$,
                 '42501', null, '로그인한 사용자는 합치기 함수를 직접 못 부름');
select throws_ok($$ select private.merge_accounts('00000000-0000-0000-0000-00000000000a',
                   '00000000-0000-0000-0000-00000000000b', 'secondary') $$,
                 '42501', null, 'private 함수도 못 부름');
reset role;

-- ---------- service_role 로 합치기 ----------
set local role service_role;
select throws_ok($$ select public.admin_merge_accounts('00000000-0000-0000-0000-00000000000a',
                   '00000000-0000-0000-0000-00000000000a', 'primary') $$, 'P0001', 'same_user', '같은 계정은 안 됨');
select throws_ok($$ select public.admin_merge_accounts('00000000-0000-0000-0000-00000000000a',
                   '00000000-0000-0000-0000-00000000000b', 'both') $$, 'P0001', 'keep_save_invalid', 'keep_save 검사');
select throws_ok($$ select public.admin_merge_accounts('00000000-0000-0000-0000-00000000000a',
                   '00000000-0000-0000-0000-0000000000ff', 'primary') $$, 'P0001', 'not_found', '없는 계정');
select is(public.admin_merge_accounts('00000000-0000-0000-0000-00000000000a',
                                      '00000000-0000-0000-0000-00000000000b', 'secondary'),
          '{"role": "pet_admin", "kept_save": "secondary"}'::jsonb, '합치기 결과');
reset role;

select is((select role from public.profiles where user_id = '00000000-0000-0000-0000-00000000000a'), 'pet_admin',
          '권한은 높은 쪽 (pet_admin)');
select is((select count(*) from public.profiles where user_id = '00000000-0000-0000-0000-00000000000b'), 0::bigint,
          '합친 계정의 프로필은 지워짐');
select set_eq($$ select case when requester = '00000000-0000-0000-0000-00000000000a' then addressee else requester end,
                        status
                   from public.friendships where '00000000-0000-0000-0000-00000000000a' in (requester, addressee) $$,
              $$ values ('00000000-0000-0000-0000-00000000000c'::uuid, 'accepted'::text),
                        ('00000000-0000-0000-0000-00000000000d'::uuid, 'accepted'::text),
                        ('00000000-0000-0000-0000-00000000000e'::uuid, 'accepted'::text) $$,
              '친구: X는 한 번만, Y는 수락으로, Z는 옮겨 옴, 서로 맺은 줄은 지움');
select is((select count(*) from public.friendships
            where '00000000-0000-0000-0000-00000000000b' in (requester, addressee)), 0::bigint,
          '합친 계정의 친구 줄은 남지 않음');
select results_eq($$ select level, total, farm -> 'skin' from public.saves where user_id = '00000000-0000-0000-0000-00000000000a' $$,
                  $$ values (9, 50000::bigint, '"night"'::jsonb) $$, '고른 기록(secondary)이 주 계정으로');
select results_eq($$ select nickname, level, animal_count, flagged from public.stats
                     where user_id = '00000000-0000-0000-0000-00000000000a' $$,
                  $$ values ('Main'::text, 9, 2, false) $$, '순위 요약도 새 기록으로, 치트 표시는 켜지지 않음');
select is((select count(*) from public.saves where user_id = '00000000-0000-0000-0000-00000000000b')
        + (select count(*) from public.stats where user_id = '00000000-0000-0000-0000-00000000000b'), 0::bigint,
          '합친 계정의 기록과 요약은 지워짐');
select is((select created_by from public.pets where id = 'owl'), '00000000-0000-0000-0000-00000000000a'::uuid,
          '만든 펫은 주 계정 이름으로');
select is((select rev from public.pets where id = 'owl'), 1, '만든 사람만 바뀌면 rev 는 그대로');
select is((select owner_id from storage.objects where name = 'owl/owl_walk_32px.gif'), '00000000-0000-0000-0000-00000000000a',
          '올린 파일의 주인도 주 계정으로');

-- 순위표: X로 로그인해 친구 순위와 전체 순위에 주 계정이 한 번만 나오는지
select set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-00000000000c","role":"authenticated"}', true);
set local role authenticated;
select is((select count(*) from public.leaderboard('friends')
            where user_id in ('00000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-00000000000b')), 1::bigint,
          '친구 순위에 합친 사람은 한 번만');
select is((select count(*) - count(distinct user_id) from public.leaderboard('global')), 0::bigint,
          '전체 순위에 겹치는 사람 없음');
reset role;

-- 같은 인자로 다시 불러도 안전 (Edge Function 이 사용자 삭제 전에 실패해 다시 부르는 경우)
set local role service_role;
select lives_ok($$ select public.admin_merge_accounts('00000000-0000-0000-0000-00000000000a',
                   '00000000-0000-0000-0000-00000000000b', 'secondary') $$, '다시 불러도 오류 없음');
reset role;

-- 마지막으로 auth 사용자를 지울 수 있어야 함
select lives_ok($$ delete from auth.users where id = '00000000-0000-0000-0000-00000000000b' $$,
                '합친 계정의 auth 사용자 삭제');

select * from finish();
rollback;
