-- 내 플레이 기록 보기 (20261225000000_my_game_log.sql, 이슈 #110): 자기 줄만, 종류 거르기, 최근 것이 위, 쪽 나누기(p_before·more),
-- 기기 이름, 권한. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(20);

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a2400000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a24@test.local', now(), now()),
  ('b2400000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b24@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a2400000-0000-0000-0000-00000000000a', 'MyLogA', 'user'),
  ('b2400000-0000-0000-0000-00000000000b', 'MyLogB', 'user');
insert into public.devices (user_id, device_id, device_name) values
  ('a2400000-0000-0000-0000-00000000000a', 'dev-a', '집 PC');

-- A: 뽑기 다섯 줄 (cid 끝 1~5, 코인 n = 번호) + 구매 한 줄, B: 뽑기 한 줄
insert into public.game_log (user_id, cid, device_id, app_version, at, kind, data)
  select 'a2400000-0000-0000-0000-00000000000a', ('c2400000-0000-0000-0000-' || lpad(i::text, 12, '0'))::uuid, 'dev-a', '2.10.1', now(),
         'gacha', jsonb_build_object('batch', 1, 'cost', 5, 'results', jsonb_build_array(jsonb_build_object('kind', 'coin', 'n', i)))
    from generate_series(1, 5) i;
insert into public.game_log (user_id, cid, at, kind, data) values
  ('a2400000-0000-0000-0000-00000000000a', 'c2400000-0000-0000-0000-000000000009', now(), 'buy',
   '{"item": "skin", "id": "sakura", "price": 900, "cur": "coin"}'),
  ('b2400000-0000-0000-0000-00000000000b', 'c2400000-0000-0000-0000-000000000010', now(), 'gacha',
   '{"batch": 1, "cost": 5, "results": [{"kind": "gem", "n": 1}]}');

-- ---------- 권한 ----------
set local role anon;
select throws_ok($$ select public.my_game_log() $$, '42501', null, '로그인 안 하면 못 부름 (anon 실행 권한 없음)');
reset role;
select set_config('request.jwt.claims', '{"role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.my_game_log() $$, 'P0001', 'not_logged_in', '사용자 id 가 없으면 not_logged_in');
reset role;

-- ---------- 읽기 ----------
select set_config('request.jwt.claims', '{"sub":"a2400000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select is(jsonb_array_length(public.my_game_log() -> 'rows'), 5, '기본은 gacha 만, 자기 줄만 (B 의 줄은 없음)');
select is(public.my_game_log() -> 'more', 'false'::jsonb, '다 읽었으면 more 는 false');
select is((public.my_game_log() -> 'rows' -> 0 -> 'data' -> 'results' -> 0) ->> 'n', '5', '최근 것(나중에 넣은 줄)이 위');
select is((public.my_game_log() -> 'rows' -> 0) ->> 'cid', 'c2400000-0000-0000-0000-000000000005', 'cid 를 돌려줌');
select is((public.my_game_log() -> 'rows' -> 0) ->> 'device_name', '집 PC', '기기 이름을 devices 에서 붙임');
select is((public.my_game_log() -> 'rows' -> 0) ->> 'app_version', '2.10.1', '앱 버전');
select ok((public.my_game_log() -> 'rows' -> 0) ? 'at' and (public.my_game_log() -> 'rows' -> 0) ? 'created_at', '시각 두 개');
select is(jsonb_array_length(public.my_game_log(null, 200) -> 'rows'), 6, '종류를 비우면 모든 종류');
select is(jsonb_array_length(public.my_game_log('buy') -> 'rows'), 1, '다른 종류 하나');
select throws_ok($$ select public.my_game_log('hack') $$, 'P0001', 'game_log_invalid', '모르는 종류는 거절');

-- ---------- 쪽 나누기 ----------
select is(jsonb_array_length(public.my_game_log('gacha', 2) -> 'rows'), 2, 'p_limit 만큼만');
select is(public.my_game_log('gacha', 2) -> 'more', 'true'::jsonb, '뒤에 더 있으면 more 는 true');
select is(jsonb_array_length(public.my_game_log('gacha', 2, ((public.my_game_log('gacha', 2) -> 'rows' -> 1) ->> 'id')::bigint) -> 'rows'), 2,
          '앞 쪽 마지막 id 를 넘기면 그 다음 두 줄');
select is((public.my_game_log('gacha', 2, ((public.my_game_log('gacha', 2) -> 'rows' -> 1) ->> 'id')::bigint) -> 'rows' -> 0
           -> 'data' -> 'results' -> 0) ->> 'n', '3', '다음 쪽은 이어지는 줄부터');
select is(public.my_game_log('gacha', 2, ((public.my_game_log('gacha', 4) -> 'rows' -> 3) ->> 'id')::bigint),
          jsonb_build_object('rows', jsonb_build_array((public.my_game_log('gacha', 5) -> 'rows' -> 4)), 'more', false),
          '마지막 쪽: 남은 한 줄과 more false');
select is(jsonb_array_length(public.my_game_log('gacha', 0) -> 'rows'), 1, 'p_limit 이 1보다 작으면 1');
select is(jsonb_array_length(public.my_game_log('gacha', 1000) -> 'rows'), 5, 'p_limit 은 200까지 (다 읽음)');
reset role;

-- ---------- 다른 사람 ----------
select set_config('request.jwt.claims', '{"sub":"b2400000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select is((public.my_game_log() -> 'rows' -> 0) ->> 'cid', 'c2400000-0000-0000-0000-000000000010', 'B 는 자기 줄만 봄');
reset role;

select * from finish();
rollback;
