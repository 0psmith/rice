-- 플레이 기록 (20261223000000_game_log.sql, 이슈 #71): 앱이 보내기(log_events), 줄·data 모양 검사, 같은 줄 다시 보내기, 하루 상한,
-- 관리자 보기(admin_game_log, 종류 거르기), 권한. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(48);
delete from public.app_config where key = 'min_app_version';

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a2200000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a22@test.local', now(), now()),
  ('b2200000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b22@test.local', now(), now()),
  ('a2200000-0000-0000-0000-0000000000ad', 'authenticated', 'authenticated', 'ad22@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a2200000-0000-0000-0000-00000000000a', 'LogA', 'user'),
  ('b2200000-0000-0000-0000-00000000000b', 'LogB', 'user'),
  ('a2200000-0000-0000-0000-0000000000ad', 'LogAdm', 'admin');
insert into public.devices (user_id, device_id, device_name) values
  ('a2200000-0000-0000-0000-00000000000a', 'dev-a1', '사무실 PC');

-- 줄 하나를 만드는 도우미 (cid 끝 번호만 다르게). 기본은 코인 한 번 뽑은 gacha 줄
create function pg_temp.row(p_n int, p_kind text default 'gacha', p_data jsonb default null, p_at text default null)
returns jsonb language sql as $$
  select jsonb_build_object(
    'cid', 'c2200000-0000-0000-0000-' || lpad(p_n::text, 12, '0'), 'device_id', 'dev-a1', 'app_version', '2.9.1',
    'at', coalesce(p_at, now()::text), 'kind', p_kind,
    'data', coalesce(p_data, '{"batch": 1, "cost": 5, "results": [{"kind": "coin", "n": 120}]}'::jsonb))
$$;
create function pg_temp.gacha(p_n int, p_results jsonb, p_batch int default 1, p_cost int default 5)
returns jsonb language sql as $$
  select pg_temp.row(p_n, 'gacha', jsonb_build_object('batch', p_batch, 'cost', p_cost, 'results', p_results))
$$;

-- ---------- 권한 ----------
set local role anon;
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.row(1))) $$, '42501', null, '로그인 안 하면 못 보냄');
select throws_ok($$ select public.admin_game_log('LogA') $$, '42501', null, '로그인 안 하면 못 봄');
reset role;
select set_config('request.jwt.claims', '{"sub":"a2200000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select * from public.game_log $$, '42501', null, '기록 표는 직접 못 읽음');
select throws_ok($$ select private.game_log_row_ok('{}') $$, '42501', null, '도우미 함수는 직접 못 부름');
select throws_ok($$ select public.admin_game_log('LogA') $$, 'P0001', 'not_admin', '일반 사용자는 관리자 보기를 못 씀');

-- ---------- 보내기 ----------
select is(public.log_events(jsonb_build_array(
            pg_temp.gacha(1, '[{"kind": "animal", "id": "cat", "n": 1}]'),
            pg_temp.gacha(2, (select jsonb_agg(v) from (values ('{"kind": "animal", "id": "cat", "n": 2, "dup": true}'::jsonb),
                ('{"kind": "gem", "n": 1}'::jsonb), ('{"kind": "coin", "n": 5000}'::jsonb), ('{"kind": "coin", "n": 5000}'::jsonb),
                ('{"kind": "coin", "n": 5000}'::jsonb), ('{"kind": "coin", "n": 5000}'::jsonb), ('{"kind": "coin", "n": 5000}'::jsonb),
                ('{"kind": "coin", "n": 5000}'::jsonb), ('{"kind": "coin", "n": 5000}'::jsonb), ('{"kind": "coin", "n": 5000}'::jsonb)) t(v)),
                10, 50))),
          2, '두 줄을 저장하고 새로 저장한 줄 수를 돌려줌');
select is(public.log_events(jsonb_build_array(pg_temp.row(1), pg_temp.row(3, 'buy', '{"item": "skin", "id": "sakura", "price": 900, "cur": "coin"}'))),
          1, '같은 cid 는 건너뛰고 새 줄만 셈 (다시 보내도 한 번만)');
select is(public.log_events(jsonb_build_array(pg_temp.row(1))), 0, '모두 이미 있는 줄이면 0');
select is(public.log_events(jsonb_build_array(
            pg_temp.row(4, 'sell', '{"crop": "데이지", "count": 12, "coins": 3400}'),
            pg_temp.row(5, 'mail', '{"key": 7, "gems": 30, "items": [{"kind": "animal", "id": "cat", "n": 1, "got": 0, "why": "owned"}]}'),
            pg_temp.row(6, 'sync', '{"before": {"gems": 3}, "after": {"gems": 10}}'),
            pg_temp.row(7, 'revert', '{"why": "edited"}'))), 4, '뽑기 밖의 종류는 객체이기만 하면 저장');
reset role;
select is((select count(*)::int from public.game_log where user_id = 'a2200000-0000-0000-0000-00000000000a'), 7, '일곱 줄만 저장됨');
select is((select array[device_id, app_version, kind, data ->> 'batch', data ->> 'cost'] from public.game_log
            where cid = 'c2200000-0000-0000-0000-000000000002'), array['dev-a1', '2.9.1', 'gacha', '10', '50'], '기기·앱 버전·종류·묶음·쓴 보석을 남김');

-- ---------- 모양 검사 (틀린 줄이 하나라도 있으면 통째로 거절) ----------
select set_config('request.jwt.claims', '{"sub":"a2200000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.log_events('[]') $$, 'P0001', 'game_log_invalid', '빈 목록은 거절');
select throws_ok($$ select public.log_events('{}') $$, 'P0001', 'game_log_invalid', '배열이 아니면 거절');
select throws_ok($$ select public.log_events((select jsonb_agg(pg_temp.row(100 + i)) from generate_series(1, 21) i)) $$, 'P0001',
                 'game_log_invalid', '21줄은 거절');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.row(10), pg_temp.row(11, 'hack'))) $$, 'P0001', 'game_log_invalid',
                 '모르는 종류는 거절');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.row(12, 'buy', '[1, 2]'))) $$, 'P0001', 'game_log_invalid',
                 'data 가 객체가 아니면 거절');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.row(13, 'buy', jsonb_build_object('x', repeat('가', 2100))))) $$, 'P0001',
                 'game_log_invalid', 'data 가 2048자를 넘으면 거절');
select is(public.log_events(jsonb_build_array(pg_temp.row(14, 'buy', jsonb_build_object('x', repeat('a', 1500))))), 1, '1500자쯤은 저장');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.row(15, 'buy', '{"a": 1}') - 'data')) $$, 'P0001', 'game_log_invalid',
                 'data 가 없으면 거절');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.row(16) || '{"x": 1}')) $$, 'P0001', 'game_log_invalid',
                 '모르는 칸이 있으면 거절');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.row(17, 'buy', '{}', '내일 아침'))) $$, 'P0001', 'game_log_invalid',
                 '시각을 못 읽으면 거절');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.row(18) || '{"cid": "nope"}')) $$, 'P0001', 'game_log_invalid',
                 'cid 모양이 틀리면 거절');
-- gacha 는 모양을 서버도 확인
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.gacha(20, '[{"kind": "coin", "n": 1}]', 2))) $$, 'P0001', 'game_log_invalid',
                 'gacha: 묶음은 1 또는 10만 (그리고 결과 수와 같아야 함)');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.gacha(21, '[{"kind": "weapon", "n": 1}]'))) $$, 'P0001', 'game_log_invalid',
                 'gacha: 모르는 결과 종류는 거절');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.gacha(22, '[{"kind": "animal", "id": "Bad Id", "n": 1}]'))) $$, 'P0001',
                 'game_log_invalid', 'gacha: 동물 id 모양이 틀리면 거절');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.gacha(23, '[{"kind": "animal", "n": 1}]'))) $$, 'P0001',
                 'game_log_invalid', 'gacha: 동물에 id 가 없으면 거절');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.gacha(24, '[{"kind": "coin", "n": 0}]'))) $$, 'P0001',
                 'game_log_invalid', 'gacha: n 이 1보다 작으면 거절');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.gacha(25, '[{"kind": "coin", "n": 1.5}]'))) $$, 'P0001',
                 'game_log_invalid', 'gacha: n 이 정수가 아니면 거절');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.gacha(26, '[{"kind": "gem", "n": 1001}]'))) $$, 'P0001',
                 'game_log_invalid', 'gacha: 보석이 1000 을 넘으면 거절');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.gacha(27, '[{"kind": "coin", "n": 5, "x": 1}]'))) $$, 'P0001',
                 'game_log_invalid', 'gacha: 모르는 칸이 있으면 거절');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.gacha(28, '[{"kind": "coin", "n": 5}]', 1, -1))) $$, 'P0001', 'game_log_invalid',
                 'gacha: 쓴 보석이 음수면 거절');
reset role;
select is((select count(*)::int from public.game_log where user_id = 'a2200000-0000-0000-0000-00000000000a'), 8,
          '거절한 호출은 아무것도 저장하지 않음 (1500자 줄만 더 저장됨)');

-- ---------- 시각 맞춤 ----------
select set_config('request.jwt.claims', '{"sub":"a2200000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select is(public.log_events(jsonb_build_array(pg_temp.row(30, 'reset', '{}', (now() - interval '30 days')::text),
                                              pg_temp.row(31, 'reset', '{}', (now() + interval '30 days')::text))), 2, '이상한 시각의 줄도 저장');
reset role;
select ok((select at between now() - interval '1 day' - interval '1 second' and now() - interval '1 day' + interval '1 second'
             from public.game_log where cid = 'c2200000-0000-0000-0000-000000000030'), '너무 옛날 시각은 서버 지금 -1일로 맞춤');
select ok((select at between now() + interval '1 day' - interval '1 second' and now() + interval '1 day' + interval '1 second'
             from public.game_log where cid = 'c2200000-0000-0000-0000-000000000031'), '너무 먼 미래 시각은 서버 지금 +1일로 맞춤');

-- ---------- 하루 상한 ----------
insert into public.game_log (user_id, cid, at, kind, data)
  select 'b2200000-0000-0000-0000-00000000000b', gen_random_uuid(), now(), 'sell', '{}' from generate_series(1, 2999);
select set_config('request.jwt.claims', '{"sub":"b2200000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select is(public.log_events(jsonb_build_array(pg_temp.row(40))), 1, '상한(3000줄) 바로 아래까지는 저장');
select throws_ok($$ select public.log_events(jsonb_build_array(pg_temp.row(41))) $$, 'P0001', 'game_log_limit', '24시간에 3000줄을 넘으면 거절');
select is(public.log_events(jsonb_build_array(pg_temp.row(40))), 0, '상한이 차도 이미 저장한 줄을 다시 보내면 0 (오류 없음)');
reset role;
select is((select count(*)::int from public.game_log where user_id = 'b2200000-0000-0000-0000-00000000000b'), 3000, '거절한 줄은 저장되지 않음');

-- ---------- 관리자 보기 ----------
select set_config('request.jwt.claims', '{"sub":"a2200000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
set local role authenticated;
select is(jsonb_array_length(public.admin_game_log(' loga ', null, 200) -> 'rows'), 10, '닉네임은 공백·대소문자를 무시하고 그 사람의 줄만');
select is(public.admin_game_log('LogA') ->> 'nickname', 'LogA', '닉네임을 돌려줌');
select is((select r ->> 'device_name' from jsonb_array_elements(public.admin_game_log('LogA') -> 'rows') r
            where r ->> 'device_id' = 'dev-a1' limit 1), '사무실 PC', '기기 이름을 devices 에서 붙임');
select is(jsonb_array_length(public.admin_game_log('LogA', null, 2) -> 'rows'), 2, 'p_limit 만큼만');
select is(jsonb_array_length(public.admin_game_log('LogA', array['gacha']) -> 'rows'), 2, '종류로 거름 (gacha 둘)');
select is(jsonb_array_length(public.admin_game_log('LogA', array['buy', 'sell'], 200) -> 'rows'), 3, '종류 여러 개 (buy 둘 + sell 하나)');
select is(jsonb_array_length(public.admin_game_log('LogA', array[]::text[], 200) -> 'rows'), 10, '종류를 비우면 모두');
select is((public.admin_game_log('LogA', array['sell']) -> 'rows' -> 0 -> 'data') ->> 'crop', '데이지', 'data 를 그대로 돌려줌');
select throws_ok($$ select public.admin_game_log('Nobody') $$, 'P0001', 'game_log_unknown_nickname', '모르는 닉네임은 오류');
reset role;

select * from finish();
rollback;
