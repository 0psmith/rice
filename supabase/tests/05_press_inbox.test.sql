-- 여러 기기에서 같이 치기: press_inbox, push_presses, touch_save, saves.absorbed 와 치트 검사. 실행: npx supabase test db
-- 한 트랜잭션 안에서는 now() 가 같으므로 "흐른 시간"은 stats.updated_at 을 직접 옮겨서 만듭니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(33);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';

-- A(주 기기 'pc' + 같이 치는 'mac'), B(남), C(기기 줄 수 상한)
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a0000000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a@test.local', now(), now()),
  ('b0000000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b@test.local', now(), now()),
  ('c0000000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c@test.local', now(), now());
insert into public.profiles (user_id, nickname) values
  ('a0000000-0000-0000-0000-00000000000a', 'Ari'),
  ('b0000000-0000-0000-0000-00000000000b', 'Bora'),
  ('c0000000-0000-0000-0000-00000000000c', 'Chan');
insert into public.saves (user_id, farm, level, total, app_version, device_id, device_name) values
  ('a0000000-0000-0000-0000-00000000000a', '{"coins": 1}', 1, 100, '2.5.0', 'pc', '회사PC'),
  ('b0000000-0000-0000-0000-00000000000b', '{"coins": 1}', 1, 100, '2.5.0', 'pc-b', 'B의 PC');

select is((select absorbed from public.saves where user_id = 'a0000000-0000-0000-0000-00000000000a'), '{}'::jsonb,
          'saves.absorbed 기본값은 빈 객체');

-- ---------- A로 로그인 ----------
select set_config('request.jwt.claims', '{"sub":"a0000000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;

select throws_ok($$ select public.push_presses('mac', '맥북', -1, 0, 1) $$, 'P0001', 'presses_invalid', '음수는 안 됨');
select throws_ok($$ select public.push_presses('mac', '맥북', 1, 0, 0) $$, 'P0001', 'presses_invalid', '묶음 번호는 1부터');
select throws_ok($$ select public.push_presses('mac', '맥북', null, 0, 1) $$, 'P0001', 'presses_invalid', 'null 은 안 됨');
select throws_ok($$ select public.push_presses('mac', '맥북', 200001, 0, 1) $$, 'P0001', 'presses_too_many',
                 '키 입력은 한 번에 200000 까지');
select throws_ok($$ select public.push_presses('mac', '맥북', 0, 20001, 1) $$, 'P0001', 'presses_too_many',
                 '클릭은 한 번에 20000 까지');
select throws_ok($$ select public.push_presses('', '맥북', 1, 0, 1) $$, 'P0001', 'device_invalid', '빈 기기 id 는 안 됨');

select is(public.push_presses('mac', '맥북', 100, 5, 1),
          '{"presses": 100, "clicks": 5, "gems": 0, "seq": 1, "applied": true}'::jsonb, '처음 보낸 묶음을 더함');
select is(public.push_presses('mac', '맥북', 100, 5, 1),
          '{"presses": 100, "clicks": 5, "gems": 0, "seq": 1, "applied": false}'::jsonb, '같은 번호를 다시 보내면 더하지 않음');
select is(public.push_presses('mac', '맥북', 50, 0, 2) ->> 'presses', '150', '다음 번호는 누적에 더함');
select is(public.push_presses('mac', null, 10, 1, null) -> 'applied', 'true'::jsonb, '번호 없이도 더함');
select results_eq($$ select device_name, presses, clicks, seq from public.press_inbox $$,
                  $$ values ('맥북'::text, 160::bigint, 6::bigint, 2::bigint) $$,
                  '누적과 번호 (이름을 주지 않으면 그대로)');
select is(public.push_presses('mac', '맥북', 0, 0, 1) ->> 'seq', '2', '지난 번호는 지금 번호를 알려 줌 (다시 맞추기용)');

select throws_ok($$ insert into public.press_inbox (user_id, device_id, presses)
                   values ('a0000000-0000-0000-0000-00000000000a', 'x', 999) $$, '42501', null,
                 '우편함에 직접 넣을 수 없음');
select throws_ok($$ update public.press_inbox set presses = 999999 $$, '42501', null, '우편함을 직접 고칠 수 없음');
select throws_ok($$ delete from public.press_inbox $$, '42501', null, '우편함을 직접 지울 수 없음');

-- touch_save
select ok(public.touch_save('pc') is not null, '주 기기는 켜 있음을 새로 함');
select ok(public.touch_save('mac') is null, '주 기기가 아니면 null (아무것도 안 바뀜)');
select is((select device_id from public.saves), 'pc', 'touch 는 기기 표시를 바꾸지 않음');
reset role;

-- touch 는 순위 요약(치트 검사 기준 시각)을 건드리지 않음
update public.stats set updated_at = '2000-01-01' where user_id = 'a0000000-0000-0000-0000-00000000000a';
set local role authenticated;
select lives_ok($$ select public.touch_save('pc') $$, 'touch');
reset role;
select is((select updated_at from public.stats where user_id = 'a0000000-0000-0000-0000-00000000000a'),
          '2000-01-01'::timestamptz, 'touch 뒤에도 순위 요약 시각은 그대로');

-- 치트 검사: 같이 친 횟수는 한도에 더해 줌 (흐른 시간 0초로 두고 확인)
update public.stats set updated_at = now(), total = 100 where user_id = 'a0000000-0000-0000-0000-00000000000a';
set local role authenticated;
select lives_ok($$ update public.saves set total = 100 + 160 + 900, farm = '{"coins": 2}',
                   absorbed = '{"mac": {"presses": 160, "clicks": 6}}' $$, '반영 위치와 함께 올림');
reset role;
select is((select flagged from public.stats where user_id = 'a0000000-0000-0000-0000-00000000000a'), false,
          '같이 친 160 + 이 기기 900 (한도 1000 + 160): 표시 없음');
update public.stats set updated_at = now() where user_id = 'a0000000-0000-0000-0000-00000000000a';
set local role authenticated;
select lives_ok($$ update public.saves set total = 1160 + 1500, farm = '{"coins": 3}',
                   absorbed = '{"mac": {"presses": 999999, "clicks": 6}}' $$, '받은 누적보다 큰 반영 위치');
reset role;
select is((select flagged from public.stats where user_id = 'a0000000-0000-0000-0000-00000000000a'), true,
          '우편함 누적을 넘는 반영 위치는 한도에 더해 주지 않음 (1500 > 1000: 표시)');

-- ---------- B로 로그인: 남의 우편함, 보내기 속도 ----------
select set_config('request.jwt.claims', '{"sub":"b0000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select is((select count(*) from public.press_inbox), 0::bigint, '남의 우편함은 안 보임');
select is(public.push_presses('pad', '패드', 5000, 0, 1) -> 'applied', 'true'::jsonb,
          '처음 보는 기기는 1시간 오프라인으로 침 것까지 보통으로 봄');
reset role;
select is((select flagged from public.stats where user_id = 'b0000000-0000-0000-0000-00000000000b'), false,
          '처음 보낸 5000 은 표시 없음');
set local role authenticated;
select lives_ok($$ select public.push_presses('pad', '패드', 2000, 0, 2) $$, '방금 보낸 기기가 바로 또 2000 (막지는 않음)');
reset role;
select is((select flagged from public.stats where user_id = 'b0000000-0000-0000-0000-00000000000b'), true,
          '0초에 2000 은 한도(1000)를 넘어 표시');

-- ---------- C: 기기 줄은 20개까지 ----------
select set_config('request.jwt.claims', '{"sub":"c0000000-0000-0000-0000-00000000000c","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ select public.push_presses('d' || i, null, 1, 0, 1) from generate_series(1, 21) i $$,
                '기기 21개에서 보냄');
select is((select count(*) from public.press_inbox), 20::bigint, '한 사람의 기기 줄은 20개까지');
reset role;

-- ---------- 로그인 안 함 ----------
set local role anon;
select throws_ok($$ select public.push_presses('mac', '맥북', 1, 0, 1) $$, '42501', null, '로그인 안 하면 못 보냄');
reset role;

select * from finish();
rollback;
