-- 우편함의 흔들기 보석 칸: press_inbox.gems, saves.absorbed_gems, push_presses 의 p_gems. 실행: npx supabase test db
-- 설계: docs/plans/2026-12-05-웹-버전.md "흔들기 보석 보내기". 서버 일은 20261217000000_inbox_gems.sql
begin;
create extension if not exists pgtap with schema extensions;
select plan(31);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';

-- A(주 기기 'pc' + 같이 치는 'mac'), B(보석은 속도 표시에 안 들어감을 확인)
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a0000000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a@test.local', now(), now()),
  ('b0000000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b@test.local', now(), now());
insert into public.profiles (user_id, nickname) values
  ('a0000000-0000-0000-0000-00000000000a', 'Ari'),
  ('b0000000-0000-0000-0000-00000000000b', 'Bora');
insert into public.saves (user_id, farm, level, total, app_version, device_id, device_name) values
  ('a0000000-0000-0000-0000-00000000000a', '{"coins": 1}', 1, 100, '2.9.0', 'pc', '회사PC'),
  ('b0000000-0000-0000-0000-00000000000b', '{"coins": 1}', 1, 100, '2.9.0', 'pc-b', 'B의 PC');

select is((select absorbed_gems from public.saves where user_id = 'a0000000-0000-0000-0000-00000000000a'), '{}'::jsonb,
          'saves.absorbed_gems 기본값은 빈 객체');
select is((select absorbed from public.saves where user_id = 'a0000000-0000-0000-0000-00000000000a'), '{}'::jsonb,
          '예전 saves.absorbed 는 그대로 빈 객체');

-- 서명: 예전 다섯 인자는 없어지고 여섯 인자만 남음 (둘이 있으면 PostgREST 가 분간하지 못함)
select hasnt_function('public', 'push_presses', array['text', 'text', 'bigint', 'bigint', 'bigint'],
                      '예전 다섯 인자 push_presses 는 지움');
select has_function('public', 'push_presses', array['text', 'text', 'bigint', 'bigint', 'bigint', 'bigint'],
                    '여섯 인자 push_presses');

-- ---------- A로 로그인 ----------
select set_config('request.jwt.claims', '{"sub":"a0000000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;

-- (a) p_gems 없이: 보석 0, 횟수는 지금처럼
select is(public.push_presses('mac', '맥북', 100, 5, 1),
          '{"presses": 100, "clicks": 5, "gems": 0, "seq": 1, "applied": true}'::jsonb,
          'p_gems 없이 부르면 gems 0, 횟수는 그대로 더함');
select is(public.push_presses(p_device_id => 'mac', p_device_name => '맥북', p_presses => 10, p_clicks => 1, p_seq => 2),
          '{"presses": 110, "clicks": 6, "gems": 0, "seq": 2, "applied": true}'::jsonb,
          '이름 붙인 인자로 p_gems 없이 불러도 됨 (예전 PC 앱 호출)');

-- (b) 두 번 보내면 누적
select is(public.push_presses('mac', '맥북', 0, 0, 3, 3) ->> 'gems', '3', 'p_gems 3 을 더함');
select is(public.push_presses(p_device_id => 'mac', p_device_name => '맥북', p_presses => 0, p_clicks => 0, p_seq => 4,
                              p_gems => 3),
          '{"presses": 110, "clicks": 6, "gems": 6, "seq": 4, "applied": true}'::jsonb,
          '다른 번호로 또 3: 누적 6 (횟수는 그대로)');

-- (c) 같은 번호면 보석도 더하지 않음
select is(public.push_presses('mac', '맥북', 0, 0, 4, 3),
          '{"presses": 110, "clicks": 6, "gems": 6, "seq": 4, "applied": false}'::jsonb,
          '같은 번호를 다시 보내면 보석도 6 그대로, applied=false');
select is(public.push_presses('mac', '맥북', 0, 0, 2, 50) ->> 'gems', '6', '지난 번호도 보석을 더하지 않음');

-- 번호 없이도 더함 (예전 방식 호출과 같은 규칙)
select is(public.push_presses('mac', null, 0, 0, null, 2) ->> 'gems', '8', '번호 없이도 보석을 더함');

select results_eq($$ select device_name, presses, clicks, gems, seq from public.press_inbox $$,
                  $$ values ('맥북'::text, 110::bigint, 6::bigint, 8::bigint, 4::bigint) $$,
                  '우편함 줄: 누적 보석 8, 번호는 4 그대로');

-- (d) 100 까지, 101 부터 오류
select lives_ok($$ select public.push_presses('pad', '패드', 0, 0, 1, 100) $$, '한 번에 100 까지는 됨');
select is((select gems from public.press_inbox where device_id = 'pad'), 100::bigint, '100 이 쌓임');
select throws_ok($$ select public.push_presses('pad', '패드', 0, 0, 2, 101) $$, 'P0001', 'presses_too_many',
                 '보석은 한 번에 100 까지: 101 은 오류');
select is((select gems from public.press_inbox where device_id = 'pad'), 100::bigint, '오류가 난 묶음은 더해지지 않음');

-- (e) 음수·null
select throws_ok($$ select public.push_presses('pad', '패드', 0, 0, 2, -1) $$, 'P0001', 'presses_invalid',
                 '음수 보석은 오류');
select throws_ok($$ select public.push_presses('pad', '패드', 0, 0, 2, null) $$, 'P0001', 'presses_invalid',
                 'null 보석은 오류');

-- 기존 검사는 그대로
select throws_ok($$ select public.push_presses('mac', '맥북', 200001, 0, 9, 0) $$, 'P0001', 'presses_too_many',
                 '키 입력은 한 번에 200000 까지 (그대로)');
select throws_ok($$ select public.push_presses('', '맥북', 1, 0, 9, 0) $$, 'P0001', 'device_invalid', '빈 기기 id 는 안 됨 (그대로)');

-- 우편함은 직접 고칠 수 없음 (보석도)
select throws_ok($$ update public.press_inbox set gems = 999999 $$, '42501', null, '우편함의 보석을 직접 고칠 수 없음');

-- (f) saves.absorbed_gems: 객체만
select throws_ok($$ update public.saves set absorbed_gems = '[]' $$, '23514', null, 'absorbed_gems 에 배열을 넣으면 check 위반');
select throws_ok($$ update public.saves set absorbed_gems = '"x"' $$, '23514', null, 'absorbed_gems 에 글자를 넣어도 check 위반');
select lives_ok($$ update public.saves set absorbed_gems = '{"mac": 6}' $$, '객체는 올릴 수 있음');
select is((select absorbed_gems from public.saves), '{"mac": 6}'::jsonb, '반영 위치가 저장됨');

-- (g) 예전 PATCH 처럼 absorbed_gems 를 빼고 saves 를 고쳐도 그대로
select lives_ok($$ update public.saves set total = 200, farm = '{"coins": 5}', absorbed = '{"mac": {"presses": 110, "clicks": 6}}' $$,
                'absorbed_gems 없이 기록을 올림 (예전 앱)');
select is((select absorbed_gems from public.saves), '{"mac": 6}'::jsonb, 'absorbed_gems 는 그대로');
reset role;

-- ---------- B로 로그인: 보석은 속도 표시에 들어가지 않음 ----------
select set_config('request.jwt.claims', '{"sub":"b0000000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ select public.push_presses('pad', '패드', 0, 0, 1, 100) $$, '처음 보는 기기가 보석 100');
select lives_ok($$ select public.push_presses('pad', '패드', 0, 0, 2, 100) $$, '바로 또 보석 100 (막지는 않음)');
reset role;
select is((select flagged from public.stats where user_id = 'b0000000-0000-0000-0000-00000000000b'), false,
          '보석만 보내면 매크로 표시가 켜지지 않음');

-- ---------- 로그인 안 함 ----------
set local role anon;
select throws_ok($$ select public.push_presses('mac', '맥북', 1, 0, 1, 1) $$, '42501', null, '로그인 안 하면 못 보냄');
reset role;

select * from finish();
rollback;
