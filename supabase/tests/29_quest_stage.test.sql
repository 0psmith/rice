-- 도전과제 한 단계씩 받기와 '만렙 찍은 작물 개수' (20261231000010_quest_stage.sql, 이슈 #207):
-- 범위·기본값·저장된 설정에 crop_max 줄, 작물 만렙(서버 콘텐츠 레벨표·예약 중이면 내장 만렙), crop_max 진행도(앱 값과 작은 쪽),
-- quest_claim 의 p_all (거짓이면 과제마다 한 단계, 참이면 쌓인 단계 모두), 예전 앱처럼 p_all 없이 부르기, 권한. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(31);
delete from public.app_config where key = 'min_app_version';
update public.app_config set value = '5' where key = 'exp_cap_mult';     -- 총 30000번이면 레벨 71 까지 (27번과 같음)

-- 서버 작물: '서버작물' 레벨표 3줄 (이미 적용), '나중작물' 레벨표 2줄 (아직 예약 중이라 적용 전)
insert into public.content (kind, id, data, effective_at) values
  ('crop', 'srvcrop', '{"name": "서버작물", "unlock": 1, "price": 10, "steps": [1, 1, 1], "levels": [[1, 1], [2, 2], [3, 0]]}',
   now() - interval '1 hour'),
  ('crop', 'latecrop', '{"name": "나중작물", "unlock": 1, "price": 10, "steps": [1, 1, 1], "levels": [[1, 1], [2, 0]]}',
   now() + interval '1 hour');

-- D: 동물 35종, 레벨 25, 만렙 작물 셋(내장 만렙 둘 + 서버작물 3) + 한 레벨 모자란 작물 + 예약 중인 작물 2레벨
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('d2900000-0000-0000-0000-00000000000d', 'authenticated', 'authenticated', 'd29@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values ('d2900000-0000-0000-0000-00000000000d', 'StageD', 'user');
insert into public.saves (user_id, farm, level, total) values
  ('d2900000-0000-0000-0000-00000000000d',
   jsonb_build_object(
     'animals', (select jsonb_object_agg('a' || i, 1) from generate_series(1, 35) i),
     'crops', jsonb_build_array(
       jsonb_build_object('id', '쌀', 'level', private.crop_level_max()),
       jsonb_build_object('id', '감자', 'level', private.crop_level_max()),
       jsonb_build_object('id', '서버작물', 'level', 3),
       jsonb_build_object('id', '보리', 'level', private.crop_level_max() - 1),
       jsonb_build_object('id', '나중작물', 'level', 2)),
     'counts', '{"keys": 0, "clicks": 0}'::jsonb),
   25, 30000);

-- ---------- 범위·기본값·저장된 설정 ----------
select is((select array[lo, hi] from private.quest_ach_types() where kind = 'crop_max'), array[1, 100]::bigint[], 'crop_max 단계 범위 1~100');
select is((select e from jsonb_array_elements(private.quest_default() -> 'achievements') e where e ->> 'type' = 'crop_max'),
          '{"id": "crop_max", "type": "crop_max", "name": "작물 만렙까지 키우기", "step": 1, "gems": 10}'::jsonb,
          '기본 설정에 작물 만렙까지 키우기 (단계 1, 보석 10, max 없음, 이름은 이슈 #256)');
select is((select count(*) from jsonb_array_elements((select value::jsonb from public.app_config where key = 'quests') -> 'achievements') e
            where e ->> 'type' = 'crop_max'), 1::bigint, '저장된 설정에 crop_max 줄을 한 번 더함');
select is(public.quest_config() -> 'achievements' -> 16 ->> 'id', 'crop_max', 'quest_config 의 도전과제 17번째(이슈 #256 순서, 뒤에 숨긴 두 줄)에 보임');
select is(private.quest_line('achievements', '{"id": "m", "type": "crop_max", "name": "x", "step": 101, "gems": 1}'), null::jsonb,
          '단계 범위 밖이면 그 줄을 뺌');

-- ---------- 작물 만렙 ----------
select ok(private.crop_level_max() >= 1, '내장 만렙 (앱 작물 표와 같은지는 tests/test_server_rules.py)');
select is(private.crop_top_level('서버작물'), 3::bigint, '서버 콘텐츠 작물은 그 레벨표 길이');
select is(private.crop_top_level('나중작물'), private.crop_level_max(), '아직 예약 중인 새 작물(prev 없음)은 내장 만렙');
select is(private.crop_top_level('쌀'), private.crop_level_max(), '서버 콘텐츠에 없는 작물은 내장 만렙');
update public.content set data = '{"name": "서버작물", "unlock": 1, "price": 10, "steps": [1, 1, 1], "levels": [[1, 1], [2, 2], [3, 3], [4, 0]]}',
                          effective_at = now() + interval '1 hour' where id = 'srvcrop';
select is(private.crop_top_level('서버작물'), 3::bigint, '레벨표를 늘리는 예약이 걸려 있으면 지금 적용 중인 prev 의 길이');

-- ---------- 진행도 ----------
select is(private.ach_progress((select farm from public.saves where user_id = 'd2900000-0000-0000-0000-00000000000d'), 1, 'crop_max'),
          3::bigint, '만렙 작물 수: 내장 만렙 둘 + 서버작물 3레벨 (한 레벨 모자람·예약 중 작물은 안 셈)');
select is(private.ach_progress((select farm from public.saves where user_id = 'd2900000-0000-0000-0000-00000000000d'), 1, 'crop_max', 2),
          2::bigint, '앱이 보낸 수가 작으면 그 수');
select is(private.ach_progress(jsonb_build_object('crops', jsonb_build_array(
            jsonb_build_object('id', '쌀', 'level', private.crop_level_max() + 5), jsonb_build_object('id', '쌀', 'level', private.crop_level_max()),
            '"x"'::jsonb, jsonb_build_object('level', 999), jsonb_build_object('id', 3, 'level', 999))), 1, 'crop_max'),
          1::bigint, '같은 이름은 한 번, 객체가 아니거나 이름이 글자가 아닌 줄은 안 셈');
select is(array[private.ach_progress('{}', 1, 'crop_max'), private.ach_progress('"x"', 1, 'crop_max')], array[0, 0]::bigint[],
          '작물이 없거나 이상한 농장은 0');

-- ---------- 권한 ----------
set local role anon;
select throws_ok($$ select public.quest_claim(null, array['animals'], null, true) $$, '42501', null, '로그인 안 하면 새 quest_claim 못 부름');
reset role;
select ok(to_regprocedure('public.quest_claim(text[],text[],jsonb)') is null, '예전 세 인자 함수는 지움');
select ok(to_regprocedure('public.quest_claim(text[],text[],jsonb,boolean)') is not null, '네 인자 함수');

-- 아래 받기 테스트는 이슈 #256 전 도전과제 값으로 돕니다 (레벨 달성·작물 레벨업 보임, 작물 모으기 10종마다, 바구니 꽉 채움 보석 30)
update public.app_config c
   set value = jsonb_set(private.quest_default(), '{achievements}',
                         (select jsonb_agg(case e ->> 'id' when 'crops' then e - 'hidden' || '{"step": 10}'
                                                           when 'basket_full' then e - 'hidden' || '{"gems": 30}'
                                                           else e - 'hidden' end order by i)
                            from jsonb_array_elements(private.quest_default() -> 'achievements') with ordinality t(e, i)))::text
 where c.key = 'quests';

-- ---------- 한 단계씩 받기 ----------
select set_config('request.jwt.claims', '{"sub":"d2900000-0000-0000-0000-00000000000d","role":"authenticated"}', true);
set local role authenticated;
select set_config('q.s1', public.quest_claim(null, array['animals', 'level'])::text, true);
select is(current_setting('q.s1')::jsonb -> 'done', '["animals", "level"]'::jsonb, '동물 35 (3단계 쌓임)·레벨 25 (2단계 쌓임)');
select is((current_setting('q.s1')::jsonb #>> '{grant,gems}')::int, 15, 'p_all 없이: 과제마다 한 단계 (동물 5 + 레벨 10)');
select is(public.quest_state() -> 'ach' -> 'animals', '10'::jsonb, '받은 데까지는 다음 문턱 하나 (10)');
reset role;
select is((select detail -> 'ach' from public.quest_grants where id = (current_setting('q.s1')::jsonb #>> '{grant,id}')::bigint),
          '{"animals": [0, 10], "level": [0, 10]}'::jsonb, 'grant 기록에 [이전 upto, 새 upto]');
set local role authenticated;
select is((public.quest_claim(null, array['animals'], null, false) #>> '{grant,gems}')::int, 5, '두 번째 [수령]도 한 단계');
select is(public.quest_state() -> 'ach' -> 'animals', '20'::jsonb, 'upto 20');
-- 예전 앱처럼 p_all 없이 이름 인자로
select is((public.quest_claim(p_daily => null, p_ach => array['animals'], p_progress => null) #>> '{grant,gems}')::int, 5,
          '예전 앱 모양(세 이름 인자)도 불리고 한 단계');
select is(public.quest_claim(null, array['animals']) -> 'refused', '[{"id": "animals", "why": "not_done"}]'::jsonb,
          '세 단계를 다 받으면 다음 문턱 40 전이라 not_done');

-- ---------- [모두 받기]: p_all ----------
select set_config('q.s2', public.quest_claim(null, array['level', 'animals'], null, true)::text, true);
select is(current_setting('q.s2')::jsonb - 'grant', '{"done": ["level"], "refused": [{"id": "animals", "why": "not_done"}]}'::jsonb,
          'p_all: 남은 레벨 단계만, 동물은 받을 것 없음');
select is(public.quest_state() -> 'ach' -> 'level', '20'::jsonb, '레벨 upto 20 (쌓인 단계 모두)');

-- ---------- 만렙 찍은 작물 개수 받기 ----------
select is(public.quest_claim(null, array['crop_max'], '{"crop_max": 0}') -> 'refused', '[{"id": "crop_max", "why": "not_done"}]'::jsonb,
          '앱이 0 이라고 보내면 not_done');
select is((public.quest_claim(null, array['crop_max'], '{"crop_max": 3}') #>> '{grant,gems}')::int, 10, '한 단계 = 보석 10');
select set_config('q.s3', public.quest_claim(null, array['crop_max'], '{"crop_max": 99}', true)::text, true);
select is((current_setting('q.s3')::jsonb #>> '{grant,gems}')::int, 20,
          'p_all: 남은 두 단계 (앱이 99 를 보내도 서버가 센 3 까지)');
select is(public.quest_state() -> 'ach' -> 'crop_max', '3'::jsonb, 'crop_max upto 3');
reset role;

select * from finish();
rollback;
