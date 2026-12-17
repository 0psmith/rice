-- 세트 도전과제 (20270101000060_collect_sets.sql, 이슈 #262): 모을 것 검사, 가진 수 세기(기간제 제외, 같은 동물은 1개), quest_config 의 sets,
-- quest_claim(서버 기록으로 판단, 한 번만, 필요 수를 바꿔도 다시 못 받음, 숨김·지움), 관리자 저장·지우기·권한, 정책 번호. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(44);
delete from public.app_config where key = 'min_app_version';
delete from public.quest_sets;

-- U: 세 개 다 가짐, V: 하나만(효과는 기간제), ADM: 관리자
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('e3600000-0000-0000-0000-00000000000e', 'authenticated', 'authenticated', 'u36@test.local', now(), now()),
  ('f3600000-0000-0000-0000-00000000000f', 'authenticated', 'authenticated', 'v36@test.local', now(), now()),
  ('a3600000-0000-0000-0000-0000000000ad', 'authenticated', 'authenticated', 'ad36@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('e3600000-0000-0000-0000-00000000000e', 'SetU', 'user'),
  ('f3600000-0000-0000-0000-00000000000f', 'SetV', 'user'),
  ('a3600000-0000-0000-0000-0000000000ad', 'SetAdm', 'admin');
insert into public.saves (user_id, farm, level, total) values
  ('e3600000-0000-0000-0000-00000000000e',
   '{"skins": ["green", "spring"], "effects": ["petal"], "frames": [], "animals": {"crane": 3}}', 1, 10),
  ('f3600000-0000-0000-0000-00000000000f',
   '{"skins": ["spring"], "effects": [], "frames": [], "animals": {"crane": 0}, "rent": {"effect": {"petal": 99999999999}}}', 1, 10);

-- ---------- 모을 것 검사 ----------
select is(private.set_need_ok('[{"kind": "skin", "id": "spring"}, {"kind": "animal", "id": "crane"}]'), true, '맞는 목록');
select is(array[private.set_need_ok(null), private.set_need_ok('{}'), private.set_need_ok('[]'), private.set_need_ok('[1]'),
                private.set_need_ok('[{"kind": "font", "id": "a"}]'), private.set_need_ok('[{"kind": "skin", "id": "A"}]'),
                private.set_need_ok('[{"kind": "skin"}]'), private.set_need_ok('[{"kind": "skin", "id": "a", "n": 1}]'),
                private.set_need_ok('[{"kind": "skin", "id": "a"}, {"id": "a", "kind": "skin"}]')],
          array[false, false, false, false, false, false, false, false, false],
          '틀린 목록 (없음, 객체, 빈 목록, 객체 아닌 줄, 글꼴, 대문자, id 없음, 모르는 칸, 같은 것 둘)');
select is(array[private.set_need_ok((select jsonb_agg(jsonb_build_object('kind', 'animal', 'id', 'a' || i)) from generate_series(1, 30) i)),
                private.set_need_ok((select jsonb_agg(jsonb_build_object('kind', 'animal', 'id', 'a' || i)) from generate_series(1, 31) i))],
          array[true, false], '30개까지');

-- ---------- 가진 수 ----------
select is((select private.set_owned(s.farm, '[{"kind": "skin", "id": "spring"}, {"kind": "effect", "id": "petal"}, {"kind": "animal", "id": "crane"}]')
             from public.saves s where s.user_id = 'e3600000-0000-0000-0000-00000000000e'), 3, '같은 동물 3마리는 1개로 셈');
select is((select private.set_owned(s.farm, '[{"kind": "skin", "id": "spring"}, {"kind": "effect", "id": "petal"}, {"kind": "animal", "id": "crane"}]')
             from public.saves s where s.user_id = 'f3600000-0000-0000-0000-00000000000f'), 1, '기간제 효과와 0마리는 세지 않음');
select is(private.set_owned('{"skins": "spring", "animals": [1]}', '[{"kind": "skin", "id": "spring"}, {"kind": "animal", "id": "crane"}, {"kind": "frame", "id": "x"}]'),
          0, '모양이 이상한 농장은 0');
select is(private.set_owned('{"frames": ["gold"]}', '[{"kind": "frame", "id": "gold"}]'), 1, '테두리');
select is(array[private.set_no('set_12'), private.set_no('set_0'), private.set_no('set_'), private.set_no('animals'), private.set_no('set_1x')],
          array[12, null, null, null, null]::bigint[], 'id 모양');

-- ---------- 권한 ----------
select set_config('request.jwt.claims', '{"sub":"e3600000-0000-0000-0000-00000000000e","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.admin_sets() $$, 'P0001', 'not_admin', '관리자만 목록');
select throws_ok($$ select public.admin_save_set(null, '{}') $$, 'P0001', 'not_admin', '관리자만 저장');
select throws_ok($$ select public.admin_delete_set('set_1') $$, 'P0001', 'not_admin', '관리자만 지우기');
select throws_ok($$ select * from public.quest_sets $$, '42501', null, '표는 직접 못 읽음');
reset role;
set local role anon;
select throws_ok($$ select public.admin_sets() $$, '42501', null, '로그인 전에는 부를 수 없음');
select is(public.quest_config() -> 'sets', '[]'::jsonb, '세트가 없으면 빈 목록 (로그인 전에도 읽음)');
reset role;

-- ---------- 저장 ----------
create temp table t36 (k text primary key, v jsonb);
grant all on t36 to authenticated;
select set_config('request.jwt.claims', '{"sub":"a3600000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
insert into t36 select 'ver', to_jsonb(version) from public.policy_head_state where id = 1;
set local role authenticated;
insert into t36 values ('def', '{"name": " 무릉도원 모으기 ", "count": 3, "gems": 5,
  "need": [{"kind": "skin", "id": "spring"}, {"kind": "effect", "id": "petal"}, {"kind": "animal", "id": "crane"}],
  "items": [{"kind": "frame", "id": "taoyuan", "n": 1}]}');
insert into t36 select 'set', public.admin_save_set(null, (select v from t36 where k = 'def'));
select is((select v ->> 'name' from t36 where k = 'set'), '무릉도원 모으기', '이름 앞뒤 공백을 뺌');
select ok((select v ->> 'id' from t36 where k = 'set') ~ '^set_[0-9]+$', '번호는 서버가 매김');
select is((select v - 'id' - 'name' from t36 where k = 'set'), (select v - 'name' from t36 where k = 'def'), '나머지 칸은 그대로');
select throws_ok($$ select public.admin_save_set(null, (select v || '{"name": "  "}' from t36 where k = 'def')) $$, 'P0001', 'set_invalid', '빈 이름');
select throws_ok($$ select public.admin_save_set(null, (select v || '{"name": "가나다라마바사아자차카타파하가나다라마바사"}' from t36 where k = 'def')) $$,
                 'P0001', 'set_invalid', '21자 이름');
select throws_ok($$ select public.admin_save_set(null, (select v || '{"count": 4}' from t36 where k = 'def')) $$, 'P0001', 'set_invalid', '필요 수가 모을 것보다 많음');
select throws_ok($$ select public.admin_save_set(null, (select v || '{"count": 0}' from t36 where k = 'def')) $$, 'P0001', 'set_invalid', '필요 수 0');
select throws_ok($$ select public.admin_save_set(null, (select v || '{"gems": 1001}' from t36 where k = 'def')) $$, 'P0001', 'set_invalid', '보석 1001');
select throws_ok($$ select public.admin_save_set(null, (select v || '{"gems": 0, "items": []}' from t36 where k = 'def')) $$, 'P0001', 'set_invalid', '보상 없음');
select throws_ok($$ select public.admin_save_set(null, (select v - 'items' from t36 where k = 'def')) $$, 'P0001', 'set_invalid', '보상 물건 칸 없음');
select throws_ok($$ select public.admin_save_set(null, (select v || '{"hidden": 1}' from t36 where k = 'def')) $$, 'P0001', 'set_invalid', '숨김은 참/거짓');
select throws_ok($$ select public.admin_save_set('set_999999', (select v from t36 where k = 'def')) $$, 'P0001', 'set_missing', '없는 세트');
select is(public.quest_config() -> 'sets', (select jsonb_build_array(v) from t36 where k = 'set'), '설정에 세트가 보임');
reset role;
select ok((select version from public.policy_head_state where id = 1) > (select (v #>> '{}')::bigint from t36 where k = 'ver'), '정책 번호가 오름');

-- ---------- 받기 ----------
select set_config('request.jwt.claims', '{"sub":"f3600000-0000-0000-0000-00000000000f","role":"authenticated"}', true);
set local role authenticated;
select is(public.quest_claim('{}', array[(select v ->> 'id' from t36 where k = 'set')],
                             jsonb_build_object((select v ->> 'id' from t36 where k = 'set'), 99)) -> 'refused' -> 0 ->> 'why',
          'not_done', '다 모으지 못했으면 앱이 큰 수를 보내도 거절');
reset role;
select set_config('request.jwt.claims', '{"sub":"e3600000-0000-0000-0000-00000000000e","role":"authenticated"}', true);
set local role authenticated;
insert into t36 select 'got', public.quest_claim('{}', array[(select v ->> 'id' from t36 where k = 'set'), 'set_999999'], null, true);
select is((select (v -> 'grant') - 'id' from t36 where k = 'got'), '{"gems": 5, "items": [{"kind": "frame", "id": "taoyuan", "n": 1}]}'::jsonb,
          '보석과 테두리를 받음');
select is((select v -> 'done' from t36 where k = 'got'), (select jsonb_build_array(v ->> 'id') from t36 where k = 'set'), '받은 id');
select is((select v -> 'refused' -> 0 ->> 'why' from t36 where k = 'got'), 'unknown', '없는 세트는 unknown');
select is((public.quest_state() -> 'ach' ->> (select v ->> 'id' from t36 where k = 'set')), '1', '받은 데까지 1');
select is(public.quest_claim('{}', array[(select v ->> 'id' from t36 where k = 'set')], null, true) -> 'refused' -> 0 ->> 'why', 'claimed', '한 번만');
reset role;

-- ---------- 고치기 ----------
select set_config('request.jwt.claims', '{"sub":"a3600000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
set local role authenticated;
select is((public.admin_sets() -> 0 ->> 'claimed')::int, 1, '받은 사람 수');
select is(public.admin_save_set((select v ->> 'id' from t36 where k = 'set'), (select v || '{"count": 1}' from t36 where k = 'def')) ->> 'count', '1', '필요 수를 1로');
reset role;
select set_config('request.jwt.claims', '{"sub":"e3600000-0000-0000-0000-00000000000e","role":"authenticated"}', true);
set local role authenticated;
select is(public.quest_claim('{}', array[(select v ->> 'id' from t36 where k = 'set')], null, true) -> 'refused' -> 0 ->> 'why', 'claimed',
          '필요 수를 바꿔도 이미 받은 사람은 다시 받지 못함');
reset role;

-- ---------- 숨기기·지우기 ----------
select set_config('request.jwt.claims', '{"sub":"a3600000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
set local role authenticated;
select is(public.admin_save_set((select v ->> 'id' from t36 where k = 'set'), (select v || '{"count": 1, "hidden": true}' from t36 where k = 'def')) ->> 'hidden', 'true', '숨기기');
select is(array[public.quest_config() -> 'sets', jsonb_build_array(jsonb_array_length(public.admin_sets()))], array['[]', '[1]']::jsonb[],
          '숨긴 세트는 설정에서 빠지고 관리 목록에는 남음');
reset role;
select set_config('request.jwt.claims', '{"sub":"f3600000-0000-0000-0000-00000000000f","role":"authenticated"}', true);
set local role authenticated;
select is(public.quest_claim('{}', array[(select v ->> 'id' from t36 where k = 'set')]) -> 'refused' -> 0 ->> 'why', 'hidden', '숨긴 세트는 받지 못함');
reset role;
select set_config('request.jwt.claims', '{"sub":"a3600000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ select public.admin_delete_set((select v ->> 'id' from t36 where k = 'set')) $$, '지우기');
select is(public.admin_sets(), '[]'::jsonb, '지운 세트는 목록에서 빠짐');
select throws_ok($$ select public.admin_delete_set((select v ->> 'id' from t36 where k = 'set')) $$, 'P0001', 'set_missing', '두 번 지울 수 없음');
reset role;
select is((select count(*) from public.quest_ach where user_id = 'e3600000-0000-0000-0000-00000000000e' and ach_id like 'set\_%' and upto = 1), 1::bigint,
          '지워도 받은 기록은 남음');

select * from finish();
rollback;
