-- 도전과제 물건 보상·1회성 과제 (20270101000040_quest_items.sql, 이슈 #224):
-- 범위·종류·기본값·저장된 설정에 새 줄, quest_line 의 items·1회성 max, 농장으로 세는 새 종류(keys_reach·animal_screen·animal_taskbar),
-- 서버 기록으로 세는 종류(대표·친구·친구 농장 본 표시), quest_state 의 progress·pending items, quest_claim 의 물건(보석 0 이어도 grant,
-- 단계 수만큼 곱하고 합치고 100마리씩 나눔), 관리 설정의 items 검사, 권한. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(56);
delete from public.app_config where key = 'min_app_version';
update public.app_config set value = '5' where key = 'exp_cap_mult';

-- E: 타자 1,000,000·화면 안 동물 켬, F: 친구(E 와 accepted), G: E 에게 요청만(pending), ADM: 관리자
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('e3400000-0000-0000-0000-00000000000e', 'authenticated', 'authenticated', 'e34@test.local', now(), now()),
  ('f3400000-0000-0000-0000-00000000000f', 'authenticated', 'authenticated', 'f34@test.local', now(), now()),
  ('a3400000-0000-0000-0000-0000000000a9', 'authenticated', 'authenticated', 'g34@test.local', now(), now()),
  ('a3400000-0000-0000-0000-0000000000ad', 'authenticated', 'authenticated', 'ad34@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('e3400000-0000-0000-0000-00000000000e', 'ItemE', 'user'),
  ('f3400000-0000-0000-0000-00000000000f', 'ItemF', 'user'),
  ('a3400000-0000-0000-0000-0000000000a9', 'ItemG', 'user'),
  ('a3400000-0000-0000-0000-0000000000ad', 'ItemAdm', 'admin');
insert into public.saves (user_id, farm, level, total) values
  ('e3400000-0000-0000-0000-00000000000e',
   jsonb_build_object('animals', '{"a1": 1, "a2": 1, "a3": 1}'::jsonb, 'animal_on', '["a1"]'::jsonb, 'walk_on', '[]'::jsonb,
                      'crops', '[{"id": "쌀", "level": 3}]'::jsonb, 'frames', '["rainbow"]'::jsonb,
                      'counts', '{"keys": 1000000, "clicks": 0}'::jsonb,
                      'quest', jsonb_build_object('day', private.kst_today()::text, 'keys0', 1000000, 'n', '{}'::jsonb,
                                                  'seen', '[]'::jsonb)),
   5, 30000),
  ('f3400000-0000-0000-0000-00000000000f', jsonb_build_object('animals', '{"a1": 1}'::jsonb), 1, 10);
insert into public.friendships (requester, addressee, status) values
  ('e3400000-0000-0000-0000-00000000000e', 'f3400000-0000-0000-0000-00000000000f', 'accepted'),
  ('a3400000-0000-0000-0000-0000000000a9', 'e3400000-0000-0000-0000-00000000000e', 'pending');

-- ---------- 범위·종류·기본값·저장된 설정 ----------
select is((select array[lo, hi] from private.quest_ach_types() where kind = 'keys_reach'), array[10000, 100000000]::bigint[],
          'keys_reach 단계(목표 타자) 범위 1만~1억');
select is((select array[lo, hi] from private.quest_ach_types() where kind = 'friend_visit'), array[1, 1]::bigint[], '1회성 종류는 단계 1');
select is(private.quest_one_time_kinds(),
          array['keys_reach', 'showcase_animal', 'showcase_crop', 'frame_set', 'animal_screen', 'animal_taskbar', 'friend_first',
                'friend_visit'], '1회성 종류 8개');
select is(private.quest_server_kinds(), array['showcase_animal', 'showcase_crop', 'frame_set', 'friend_first', 'friend_visit'],
          '서버 기록으로 세는 종류 5개');
select is((select e from jsonb_array_elements(private.quest_default() -> 'achievements') e where e ->> 'id' = 'keys_reach'),
          '{"id": "keys_reach", "type": "keys_reach", "name": "타자 950,914회 달성", "step": 950914, "gems": 0, "max": 1,
            "items": [{"kind": "animal", "id": "flying_squirrel", "n": 1}]}'::jsonb, '날다람쥐 과제: 타자 950,914, 보석 0, 동물 하나');
select is((select count(*) from jsonb_array_elements(private.quest_default() -> 'achievements') e
            where e ->> 'type' = any (private.quest_one_time_kinds()) and e ->> 'type' <> 'keys_reach'
              and (e ->> 'gems')::int = 5 and (e ->> 'max')::int = 1 and (e ->> 'step')::int = 1), 7::bigint,
          '튜토리얼 과제 7개는 보석 5·단계 1·최대 1');
select is((select count(distinct e ->> 'type') from jsonb_array_elements((select value::jsonb from public.app_config where key = 'quests')
                                                                       -> 'achievements') e
            where e ->> 'type' = any (private.quest_one_time_kinds())), 8::bigint, '저장된 설정에 새 줄 8개 (한 번씩)');
select is(public.quest_config() -> 'achievements', private.quest_default() -> 'achievements', 'quest_config 에 새 줄이 보임');

-- ---------- quest_line: items·1회성 max ----------
select is(private.quest_line('achievements', '{"id": "fv", "type": "friend_visit", "name": "x", "step": 1, "gems": 5, "max": 9}') -> 'max',
          '1'::jsonb, '1회성 종류는 다른 max 를 적어도 1');
select is(private.quest_line('achievements', '{"id": "fv", "type": "friend_visit", "name": "x", "step": 1, "gems": 5}') -> 'max',
          '1'::jsonb, '1회성 종류는 max 를 적지 않아도 1');
select is(private.quest_line('achievements', '{"id": "fv", "type": "friend_visit", "name": "x", "step": 1, "gems": 5, "max": 0}'),
          null::jsonb, 'max 범위 밖이면 1회성도 그 줄을 뺌');
select is(private.quest_line('achievements', '{"id": "an", "type": "animals", "name": "x", "step": 10, "gems": 5,
            "items": [{"kind": "animal", "id": "cat", "n": 2.0}, {"kind": "frame", "id": "gold", "n": 1}], "zzz": 1}') -> 'items',
          '[{"kind": "animal", "id": "cat", "n": 2}, {"kind": "frame", "id": "gold", "n": 1}]'::jsonb, '물건 목록 (n 2.0 은 2)');
select is(private.quest_line('achievements', '{"id": "an", "type": "animals", "name": "x", "step": 10, "gems": 5, "items": []}') ? 'items',
          false, '빈 물건 목록은 뺌');
select ok(private.quest_line('achievements', '{"id": "an", "type": "animals", "name": "x", "step": 10, "gems": 5, "items": null}') is not null,
          'items null 은 없는 것');
select is(private.quest_line('daily', '{"id": "g", "type": "gacha", "name": "x", "target": 1, "gems": 5,
            "items": [{"kind": "animal", "id": "cat", "n": 1}]}') ? 'items', false, '일일 줄의 items 는 모르는 칸처럼 뺌');
select is(array[
  private.quest_line('achievements', '{"id": "an", "type": "animals", "name": "x", "step": 10, "gems": 5, "items": [{"kind": "font", "id": "a", "n": 1}]}'),
  private.quest_line('achievements', '{"id": "an", "type": "animals", "name": "x", "step": 10, "gems": 5, "items": [{"kind": "skin", "id": "a", "n": 2}]}'),
  private.quest_line('achievements', '{"id": "an", "type": "animals", "name": "x", "step": 10, "gems": 5, "items": [{"kind": "animal", "id": "a", "n": 101}]}'),
  private.quest_line('achievements', '{"id": "an", "type": "animals", "name": "x", "step": 10, "gems": 5, "items": [{"kind": "animal", "id": "", "n": 1}]}'),
  private.quest_line('achievements', '{"id": "an", "type": "animals", "name": "x", "step": 10, "gems": 5, "items": [{"kind": "animal", "id": "A", "n": 1}]}'),
  private.quest_line('achievements', '{"id": "an", "type": "animals", "name": "x", "step": 10, "gems": 5, "items": [{"kind": "animal", "id": "a", "n": 1, "x": 1}]}'),
  private.quest_line('achievements', '{"id": "an", "type": "animals", "name": "x", "step": 10, "gems": 5, "items": {"kind": "animal"}}'),
  private.quest_line('achievements', '{"id": "an", "type": "animals", "name": "x", "step": 10, "gems": 5, "items": [1]}')],
  array[null, null, null, null, null, null, null, null]::jsonb[],
  '물건 규칙에 어긋나면 줄 전체를 뺌 (글꼴, 스킨 2개, 101마리, 빈 id, 대문자 id, 모르는 칸, 목록 아님, 객체 아님)');
select is(private.quest_items_ok((select jsonb_agg(jsonb_build_object('kind', 'animal', 'id', 'a' || i, 'n', 1)) from generate_series(1, 6) i)),
          false, '물건은 5줄까지');
select is(private.quest_items_ok((select jsonb_agg(jsonb_build_object('kind', 'animal', 'id', 'a' || i, 'n', 1)) from generate_series(1, 5) i)),
          true, '5줄은 됨');

-- ---------- 농장으로 세는 새 종류 ----------
select is(private.ach_progress('{"counts": {"keys": 960000}}', 1, 'keys_reach'), 960000::bigint, 'keys_reach = 평생 타자');
select is(array[private.ach_progress('{"animal_on": ["a"]}', 1, 'animal_screen'),
                private.ach_progress('{"animal_on": [], "quest": {"seen": ["animal_screen"]}}', 1, 'animal_screen'),
                private.ach_progress('{"animal_on": [], "walk_on": ["a"]}', 1, 'animal_screen')], array[1, 1, 0]::bigint[],
          'animal_screen: 지금 켠 동물 또는 켠 적 있음 (작업표시줄은 따로)');
select is(array[private.ach_progress('{"walk_on": ["a"]}', 1, 'animal_taskbar'),
                private.ach_progress('{"quest": {"seen": ["animal_taskbar"]}}', 1, 'animal_taskbar'),
                private.ach_progress('{"walk_on": "x"}', 1, 'animal_taskbar')], array[1, 1, 0]::bigint[],
          'animal_taskbar: 지금 켠 동물 또는 켠 적 있음, 모양이 이상하면 0');

-- ---------- 서버 기록으로 세는 종류 ----------
select is((select array_agg(private.quest_server_progress('e3400000-0000-0000-0000-00000000000e', k) order by o)
             from unnest(private.quest_server_kinds()) with ordinality t(k, o)), array[0, 0, 0, 1, 0]::bigint[],
          '처음: 친구 하나만 (accepted)');
select is(private.quest_server_progress('a3400000-0000-0000-0000-0000000000a9', 'friend_first'), 0::bigint, '요청만 보낸 것은 안 셈');
insert into public.showcase (user_id, crop, animals, frame) values ('e3400000-0000-0000-0000-00000000000e', null, '{a1}', null);
select is(array[private.quest_server_progress('e3400000-0000-0000-0000-00000000000e', 'showcase_animal'),
                private.quest_server_progress('e3400000-0000-0000-0000-00000000000e', 'showcase_crop'),
                private.quest_server_progress('e3400000-0000-0000-0000-00000000000e', 'frame_set')], array[1, 0, 0]::bigint[],
          '대표 동물만 정함');
update public.showcase set crop = '쌀', frame = 'rainbow' where user_id = 'e3400000-0000-0000-0000-00000000000e';
select is(array[private.quest_server_progress('e3400000-0000-0000-0000-00000000000e', 'showcase_crop'),
                private.quest_server_progress('e3400000-0000-0000-0000-00000000000e', 'frame_set')], array[1, 1]::bigint[],
          '대표 작물·테두리도 정함');
select is(private.quest_server_progress('e3400000-0000-0000-0000-00000000000e', 'nope'), 0::bigint, '모르는 종류는 0');

-- ---------- 친구 농장 보기: 표시 ----------
select set_config('request.jwt.claims', '{"sub":"e3400000-0000-0000-0000-00000000000e","role":"authenticated"}', true);
set local role authenticated;
select ok(public.quest_state() ?& array['progress', 'pending'], 'quest_state 에 progress');
select is(public.quest_state() -> 'progress' -> 'friend_visit', '0'::jsonb, '아직 친구 농장을 안 봄');
select lives_ok($$ select public.friend_farm('e3400000-0000-0000-0000-00000000000e') $$, '내 농장 보기');
select is(public.quest_state() -> 'progress' -> 'friend_visit', '0'::jsonb, '내 농장은 안 셈');
select throws_ok($$ select public.friend_farm('a3400000-0000-0000-0000-0000000000a9') $$, 'P0001', 'not_friend', '친구가 아니면 못 봄');
select is(public.quest_state() -> 'progress' -> 'friend_visit', '0'::jsonb, '못 본 농장은 안 셈');
select ok(public.friend_farm('f3400000-0000-0000-0000-00000000000f') is not null, '친구 농장 보기');
select is(public.quest_state() -> 'progress',
          '{"showcase_animal": 1, "showcase_crop": 1, "frame_set": 1, "friend_first": 1, "friend_visit": 1}'::jsonb,
          '친구 농장을 보면 friend_visit 1 (서버 진행도 전부)');
select lives_ok($$ select public.friend_farm('f3400000-0000-0000-0000-00000000000f') $$, '다시 봐도 됨 (표시는 한 줄)');
reset role;
select is((select count(*) from public.quest_marks where user_id = 'e3400000-0000-0000-0000-00000000000e'), 1::bigint, '표시는 한 줄');
select is((select provolatile from pg_proc where oid = 'public.friend_farm(uuid)'::regprocedure), 'v'::"char",
          'friend_farm 은 표시를 남기므로 volatile');

-- ---------- 받기: 물건 ----------
set local role authenticated;
select set_config('q.k', public.quest_claim(null, array['keys_reach'])::text, true);
select is(current_setting('q.k')::jsonb -> 'done', '["keys_reach"]'::jsonb, '타자 1,000,000 이라 날다람쥐 과제를 받음 (소급)');
select is((current_setting('q.k')::jsonb -> 'grant') - 'id',
          '{"gems": 0, "items": [{"kind": "animal", "id": "flying_squirrel", "n": 1}]}'::jsonb, '보석 0 이어도 물건이 있으면 grant');
select is(public.quest_state() -> 'pending',
          jsonb_build_array(jsonb_build_object('id', (current_setting('q.k')::jsonb #>> '{grant,id}')::bigint, 'gems', 0,
                                               'items', '[{"kind": "animal", "id": "flying_squirrel", "n": 1}]'::jsonb)),
          'pending 줄에 물건');
select is(public.quest_claim(null, array['keys_reach']) -> 'refused', '[{"id": "keys_reach", "why": "claimed"}]'::jsonb,
          '1회성은 한 번만');
select set_config('q.t', public.quest_claim(null, array['showcase_animal', 'showcase_crop', 'frame_set', 'friend_first',
                                                         'friend_visit', 'animal_screen', 'animal_taskbar'], null, true)::text, true);
select is(current_setting('q.t')::jsonb -> 'done',
          '["showcase_animal", "showcase_crop", "frame_set", "friend_first", "friend_visit", "animal_screen"]'::jsonb,
          '서버 기록·농장으로 다 한 튜토리얼 과제 6개');
select is(current_setting('q.t')::jsonb -> 'refused', '[{"id": "animal_taskbar", "why": "not_done"}]'::jsonb, '작업표시줄 동물은 아직');
select is((current_setting('q.t')::jsonb -> 'grant') ? 'items', false, '물건이 없으면 grant 에 items 칸 없음');
select is((current_setting('q.t')::jsonb #>> '{grant,gems}')::int, 30, '보석 5 x 6');
select is((public.quest_state() -> 'pending' -> 1) ? 'items', false, '물건 없는 pending 줄은 예전 모양 그대로');
reset role;
select is((select items from public.quest_grants where id = (current_setting('q.k')::jsonb #>> '{grant,id}')::bigint),
          '[{"kind": "animal", "id": "flying_squirrel", "n": 1}]'::jsonb, 'grant 기록에 물건');

-- 단계 수만큼 곱하고 같은 물건은 합치고 100마리씩 나눔: 동물 모으기(achievements 8, 단계 1)에 동물 60마리 + 같은 동물 줄 하나 더 + 스킨
update public.app_config c
   set value = jsonb_set(c.value::jsonb, '{achievements,8}',
                         '{"id": "animals", "type": "animals", "name": "동물 모음", "step": 1, "gems": 1,
                           "items": [{"kind": "animal", "id": "cat", "n": 60}, {"kind": "skin", "id": "night", "n": 1},
                                     {"kind": "animal", "id": "cat", "n": 1}]}')::text
 where c.key = 'quests';
set local role authenticated;
select set_config('q.m', public.quest_claim(null, array['animals'], null, true)::text, true);
select is((current_setting('q.m')::jsonb -> 'grant') - 'id',
          '{"gems": 3, "items": [{"kind": "animal", "id": "cat", "n": 100}, {"kind": "animal", "id": "cat", "n": 83},
                                 {"kind": "skin", "id": "night", "n": 1}]}'::jsonb,
          '세 단계: 고양이 61 x 3 = 183 마리는 100 + 83, 스킨은 한 번');
select is(public.quest_claim(null, array['animals']) -> 'grant', 'null'::jsonb, '받을 것이 없으면 grant 없음 (JSON null)');
reset role;

-- ---------- 관리 설정: items ----------
select set_config('request.jwt.claims', '{"sub":"a3400000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
set local role authenticated;
select set_config('q.cur', (public.quest_config() - 'sets')::text, true);
select set_config('q.bad', jsonb_set(current_setting('q.cur')::jsonb, '{achievements,1,items}',
                                     '[{"kind": "font", "id": "x", "n": 1}]')::text, true);
select throws_ok($$ select public.admin_set_quests(current_setting('q.bad')::jsonb) $$, 'P0001', 'quest_config_invalid',
                 '규칙에 어긋나는 물건은 거절');
select set_config('q.ok', jsonb_set(current_setting('q.cur')::jsonb, '{achievements,1,items}',
                                    '[{"kind": "effect", "id": "snow", "n": 1}]')::text, true);
select is(public.admin_set_quests(current_setting('q.ok')::jsonb) #> '{achievements,1,items}',
          '[{"kind": "effect", "id": "snow", "n": 1}]'::jsonb, '관리자가 과제에 물건을 붙임');
reset role;

-- ---------- 권한 ----------
select ok(not has_function_privilege('authenticated', 'private.quest_server_progress(uuid, text)', 'execute'),
          '서버 진행도 함수는 직접 못 부름');
select ok(not has_table_privilege('authenticated', 'public.quest_marks', 'select'), 'quest_marks 는 직접 못 읽음');

-- ---------- 관리자 전체 초기화는 quest_marks 도 지움 (주인 결정: 새 계정처럼) ----------
select ok((select count(*) from public.quest_marks) > 0, '초기화 전에는 친구 농장 본 표시가 있음');
select set_config('request.jwt.claims', '{"sub":"a3400000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ select public.admin_full_reset('전체 초기화', '2.14.0') $$, '관리자 전체 초기화');
reset role;
select is((select count(*) from public.quest_marks), 0::bigint, '전체 초기화 뒤 quest_marks 는 비어 있음');

select * from finish();
rollback;
