-- 일일 퀘스트·도전과제 (20261231000000_quests.sql, 이슈 #160·#161)와 오락실 판 보석 없애기 (20261231000001_arcade_no_gems.sql, 이슈 #162):
-- 설정 정리·기본값, 진행도 계산(private.ach_progress), 오늘 오락실 판 수(짧은 판·rejected·void·어제 판은 안 셈), 받기(두 번 받기, 날짜 다름,
-- 올라온 농장으로 진행도 확인, 숨긴·모르는 id, 단계 계산과 step 바꾼 뒤, 진행도가 내려간 뒤), pending·ack, 타자 도전과제는 첫 조회 때부터,
-- 관리 함수 권한·범위, arcade_finish 보석 0 과 runs_today. 실행: npx supabase test db
-- 같은 사람의 동시 받기는 pg_advisory_xact_lock 으로 하나씩이라 한 트랜잭션 안의 이 파일로는 흉내 내지 못함(같은 날 두 번 받기만 확인).
-- 테스트 안에서 now() 는 늘 같으므로 지난 판은 서버 안의 일(postgres)로 arcade_runs 에 직접 넣습니다.
begin;
create extension if not exists pgtap with schema extensions;
select plan(71);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';
-- 레벨 한도(private.level_cap)를 26번과 같은 기준으로: 총 30000번이면 레벨 71 까지
update public.app_config set value = '5' where key = 'exp_cap_mult';

create function pg_temp.head() returns bigint language sql as $$ select (public.policy_head() ->> 'version')::bigint $$;
create temp table mark (v bigint);
insert into mark values (0);
select set_config('q.def', private.quest_default()::text, true);

-- A: 기록 있음(오늘 quest), B: 서버 기록 없음, C: quest.day 가 어제, ADM: 관리자
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a2700000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a27@test.local', now(), now()),
  ('b2700000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b27@test.local', now(), now()),
  ('c2700000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c27@test.local', now(), now()),
  ('a2700000-0000-0000-0000-0000000000ad', 'authenticated', 'authenticated', 'ad27@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a2700000-0000-0000-0000-00000000000a', 'QuestA', 'user'),
  ('b2700000-0000-0000-0000-00000000000b', 'QuestB', 'user'),
  ('c2700000-0000-0000-0000-00000000000c', 'QuestC', 'user'),
  ('a2700000-0000-0000-0000-0000000000ad', 'QuestAdm', 'admin');
-- A: 동물 12종, 스킨 기본+2, 작물 둘(레벨 5·3), 바구니 300칸, 꽉 채움 표시, 타자 오늘 30000 (31000 - 1000), 뽑기 1·수확 2·판매 0
insert into public.saves (user_id, farm, level, total) values
  ('a2700000-0000-0000-0000-00000000000a',
   jsonb_build_object(
     'animals', '{"a1": 1, "a2": 1, "a3": 1, "a4": 1, "a5": 1, "a6": 1, "a7": 1, "a8": 1, "a9": 1, "a10": 1, "a11": 1, "a12": 2, "zero": 0}'::jsonb,
     'skins', '["green", "night", "sakura"]'::jsonb, 'effects', '[]'::jsonb,
     'crops', '[{"id": "쌀", "level": 5}, {"id": "감자", "level": 3}]'::jsonb,
     'basket', '{"cap": 300, "crops": {}}'::jsonb, 'auto', false, 'counts', '{"keys": 31000, "clicks": 0}'::jsonb,
     'quest', jsonb_build_object('day', private.kst_today()::text, 'keys0', 1000, 'n', '{"gacha": 1, "harvest": 2}'::jsonb,
                                 'seen', '["basket_full"]'::jsonb)),
   25, 30000),
  ('c2700000-0000-0000-0000-00000000000c',
   jsonb_build_object('animals', '{"a1": 1}'::jsonb,
                      'quest', jsonb_build_object('day', (private.kst_today() - 1)::text, 'keys0', 0, 'n', '{}'::jsonb, 'seen', '[]'::jsonb)),
   1, 10);

-- A 의 오락실 판: 오늘 정상 둘, 짧은 판, rejected, void, 어제 끝낸 판
insert into public.arcade_runs (user_id, game, started_at, ended_at, seconds, score, week, status) values
  ('a2700000-0000-0000-0000-00000000000a', 'word_rain', now() - interval '60 seconds', now(), 60, 100, private.arcade_week(0), 'done'),
  ('a2700000-0000-0000-0000-00000000000a', 'whack', now() - interval '61 seconds', now(), 61, 100, private.arcade_week(0), 'done'),
  ('a2700000-0000-0000-0000-00000000000a', 'whack', now() - interval '5 seconds', now(), 5, 100, private.arcade_week(0), 'done'),
  ('a2700000-0000-0000-0000-00000000000a', 'whack', now() - interval '60 seconds', now(), 60, 100, private.arcade_week(0), 'rejected'),
  ('a2700000-0000-0000-0000-00000000000a', 'whack', now() - interval '60 seconds', now(), 60, 100, private.arcade_week(0), 'void'),
  ('a2700000-0000-0000-0000-00000000000a', 'whack',
   (private.kst_today()::timestamp at time zone 'Asia/Seoul') - interval '61 minutes',
   (private.kst_today()::timestamp at time zone 'Asia/Seoul') - interval '60 minutes', 60, 100, private.arcade_week(0), 'done');

-- ---------- 설정과 기본값 ----------
select is((select value::jsonb from public.app_config where key = 'quests'), private.quest_default(), '마이그레이션이 기본 설정을 넣음');
select is(public.quest_config() - 'sets', private.quest_default(), 'quest_config 는 정리한 지금 설정');
select ok('quest' = any (private.game_log_kinds()), '플레이 기록 종류에 quest');
select is(private.quest_clean(null), private.quest_default(), '객체가 아니면 기본값');
select is(private.quest_clean('{"daily": [{"id": "g", "type": "gacha", "name": "뽑기", "target": 0, "gems": 1},
                                          {"id": "g", "type": "gacha", "name": "뽑기", "target": 2, "gems": 1},
                                          {"id": "g", "type": "gacha", "name": "x", "target": 3, "gems": 1}]}') -> 'daily',
          '[{"id": "g", "type": "gacha", "name": "뽑기", "target": 2, "gems": 1}]'::jsonb, '범위 밖 줄은 빼고 같은 id 는 처음 것만');
select is(private.quest_clean('{"achievements": "x"}') -> 'achievements', private.quest_default() -> 'achievements',
          '목록이 아닌 칸은 그 칸만 기본값');
select is(private.quest_clean('{"achievements": [{"id": "a", "type": "animals", "name": "x", "step": 1, "gems": 1},
                                                 {"id": "b", "type": "animals", "name": "y", "step": 1, "gems": 1}]}') -> 'achievements',
          '[{"id": "a", "type": "animals", "name": "x", "step": 1, "gems": 1}]'::jsonb, '도전과제는 종류마다 첫 줄만');
select is(jsonb_array_length(private.quest_clean(jsonb_build_object('daily',
            (select jsonb_agg(jsonb_build_object('id', 'k' || i, 'type', 'sell', 'name', '판매', 'target', 1, 'gems', 1))
               from generate_series(1, 13) i))) -> 'daily'), 12, '일일은 12줄까지');
select is(private.quest_line('achievements', '{"id": "a", "type": "auto", "name": "x", "step": 1, "gems": 2, "max": null,
                                               "hidden": false, "junk": 1}'),
          '{"id": "a", "type": "auto", "name": "x", "step": 1, "gems": 2}'::jsonb, 'max null 은 없는 것, hidden 거짓·모르는 칸은 뺌');
select is(private.quest_line('daily', '{"id": "k", "type": "keys", "name": "x", "target": 5000.0, "gems": 1}') ->> 'target', '5000',
          '5000.0 은 정수 5000');
select is(private.quest_line('daily', '{"id": "k", "type": "login", "name": "x", "target": 1, "gems": 1, "hidden": "yes"}'), null::jsonb,
          'hidden 이 참/거짓이 아니면 그 줄을 뺌');
select is(array[private.quest_line('daily', '{"id": "K", "type": "login", "name": "x", "target": 1, "gems": 1}'),
                private.quest_line('daily', '{"id": "k", "type": "login", "name": "", "target": 1, "gems": 1}'),
                private.quest_line('daily', '{"id": "k", "type": "login", "name": "x", "target": 2, "gems": 1}'),
                private.quest_line('daily', '{"id": "k", "type": "login", "name": "x", "target": 1, "gems": 1001}'),
                private.quest_line('daily', '{"id": "k", "type": "login", "name": "x", "target": 1, "gems": true}'),
                private.quest_line('daily', '{"id": "k", "type": "animals", "name": "x", "target": 1, "gems": 1}'),
                private.quest_line('achievements', '{"id": "k", "type": "keys", "name": "x", "step": 9999, "gems": 1}'),
                private.quest_line('achievements', '{"id": "k", "type": "auto", "name": "x", "step": 1, "gems": 1, "max": 0}')],
          array[null, null, null, null, null, null, null, null]::jsonb[],
          '이상한 id·이름·목표·보석·종류·단계·max 는 그 줄을 뺌');

-- ---------- 진행도 계산 ----------
select is(private.ach_progress('{"animals": {"a": 1, "b": 0, "c": 2}}', 1, 'animals'), 2::bigint, '동물: 1마리 이상 가진 종류');
select is(array[private.ach_progress('{"skins": ["green", "night", "sakura", "night"]}', 1, 'backgrounds'),
                private.ach_progress('{"skins": ["green", "night", "sakura"]}', 1, 'backgrounds', 1),
                private.ach_progress('{"skins": ["green", "night", "sakura"]}', 1, 'backgrounds', 9)],
          array[2, 1, 2]::bigint[], '배경: 기본 스킨을 뺀 가진 스킨 수, 앱이 보낸 수가 작으면 그 수');
select is(private.ach_progress('{"crops": [{"id": "a", "level": 5}, {"id": "b", "level": 5000}]}', 1, 'crop_levels'), 1003::bigint,
          '작물 레벨업: sum(레벨 - 1), 작물마다 999 까지');
select is(array[private.ach_progress('{"auto": true}', 1, 'auto'), private.ach_progress('{"quest": {"seen": ["auto"]}}', 1, 'auto'),
                private.ach_progress('{}', 1, 'auto'), private.ach_progress('{"quest": {"seen": ["basket_full"]}}', 1, 'basket_full')],
          array[1, 1, 0, 1]::bigint[], '자동 수확은 seen 이나 지금 auto, 꽉 채움은 seen');
select is(array[private.ach_progress('{"basket": {"cap": 400}}', 1, 'basket'), private.ach_progress('{}', 1, 'basket'),
                private.ach_progress('{}', 37, 'level'), private.ach_progress('{"counts": {"keys": 123}}', 1, 'keys'),
                private.ach_progress('{"effects": ["a", "a", "b"]}', 1, 'effects'),
                private.ach_progress('{"crops": [{"id": "a"}, {"id": "a"}, {"id": "b"}]}', 1, 'crops'),
                private.ach_progress('"x"', 1, 'animals'), private.ach_progress('{}', 1, 'nope')],
          array[3, 0, 37, 123, 2, 1, 0, 0]::bigint[], '바구니·레벨·타자·효과·작물 모으기(처음 작물은 빼고 셈, 이슈 #256), 이상한 농장·모르는 종류는 0');
select is(private.quest_arcade_today('a2700000-0000-0000-0000-00000000000a'), 2,
          '오늘 오락실 판: done 이고 min_seconds 이상인 오늘 판만 (짧은 판·rejected·void·어제 판은 안 셈)');

-- ---------- 권한 ----------
set local role anon;
select is(public.quest_config() -> 'daily' -> 0 ->> 'id', 'login', '로그인 안 해도 설정을 읽음');
select throws_ok($$ select public.quest_state() $$, '42501', null, '로그인 안 하면 quest_state 못 부름');
select throws_ok($$ select public.quest_claim(array['login'], null) $$, '42501', null, '로그인 안 하면 quest_claim 못 부름');
reset role;
select set_config('request.jwt.claims', '', true);
set local role authenticated;
select throws_ok($$ select public.quest_state() $$, 'P0001', 'not_logged_in', '토큰 없이 부르면 not_logged_in');
select throws_ok($$ select * from public.quest_grants $$, '42501', null, '표를 직접 읽을 수 없음 (RPC 로만)');
select throws_ok($$ select private.quest_cfg() $$, '42501', null, '도우미 함수는 직접 못 부름');
reset role;

-- 아래 받기 테스트는 이슈 #256 전 도전과제 값으로 돕니다 (레벨 달성·작물 레벨업 보임, 작물 모으기 10종마다, 바구니 꽉 채움 보석 30)
update public.app_config c
   set value = jsonb_set(private.quest_default(), '{achievements}',
                         (select jsonb_agg(case e ->> 'id' when 'crops' then e - 'hidden' || '{"step": 10}'
                                                           when 'basket_full' then e - 'hidden' || '{"gems": 30}'
                                                           else e - 'hidden' end order by i)
                            from jsonb_array_elements(private.quest_default() -> 'achievements') with ordinality t(e, i)))::text
 where c.key = 'quests';

-- ---------- A: 상태 ----------
select set_config('request.jwt.claims', '{"sub":"a2700000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select ok(public.quest_state() ?& array['now', 'day', 'daily', 'ach', 'arcade_today', 'pending'], 'quest_state 칸');
select is((public.quest_state() ->> 'arcade_today')::int, 2, '오늘 오락실 판 수');
select is(public.quest_state() -> 'ach', '{"keys": 31000}'::jsonb, '타자 도전과제만 첫 조회 때 지금 값으로 채움 (기능을 켠 때부터 셈)');

-- ---------- A: 일일 받기 ----------
select set_config('q.c1', public.quest_claim(array['login', 'gacha', 'keys1', 'keys2', 'keys3', 'arcade', 'harvest', 'sell', 'nope', 'gacha'],
                                             null)::text, true);
select is(current_setting('q.c1')::jsonb -> 'done', '["login", "gacha", "keys1", "keys2", "keys3", "harvest"]'::jsonb,
          '올라온 농장으로 확인: 로그인, 뽑기 1, 타자 30000 (31000 - keys0 1000), 수확 2');
select is(current_setting('q.c1')::jsonb -> 'refused',
          '[{"id": "arcade", "why": "not_done"}, {"id": "sell", "why": "not_done"}, {"id": "nope", "why": "unknown"}]'::jsonb,
          '오락실 2/3·판매 0 은 not_done, 모르는 id 는 unknown, 같은 id 는 한 번');
select is((current_setting('q.c1')::jsonb #>> '{grant,gems}')::int, 41, '보석은 서버 설정으로: 1 + 5 + 10 + 10 + 10 + 5');
select set_config('q.g1', current_setting('q.c1')::jsonb #>> '{grant,id}', true);
select is(public.quest_claim(array['login'], null), '{"grant": null, "done": [], "refused": [{"id": "login", "why": "claimed"}]}'::jsonb,
          '같은 날 두 번은 claimed, grant 없음');
select is((select array_agg(k order by k) from jsonb_object_keys(public.quest_state() -> 'daily') k),
          array['gacha', 'harvest', 'keys1', 'keys2', 'keys3', 'login'], 'quest_state 의 오늘 받은 일일');
select is(public.quest_state() -> 'pending', jsonb_build_array(jsonb_build_object('id', current_setting('q.g1')::bigint, 'gems', 41)),
          '아직 알리지 않은 grant 는 pending');
reset role;
select is((select count(*) from public.quest_daily_claims where user_id = 'a2700000-0000-0000-0000-00000000000a'
              and grant_id = current_setting('q.g1')::bigint and day = private.kst_today()), 6::bigint, '받은 일일 줄마다 grant 번호');

-- ---------- A: 도전과제 받기 ([모두 받기]: p_all 참이면 쌓인 단계를 모두, 한 단계씩은 29_quest_stage) ----------
set local role authenticated;
select set_config('q.c2', public.quest_claim(null, array['animals', 'backgrounds', 'level', 'auto', 'basket', 'basket_full', 'crop_levels',
                                                         'zzz'], '{"backgrounds": 1}', true)::text, true);
select is(current_setting('q.c2')::jsonb -> 'done', '["animals", "level", "basket", "basket_full", "crop_levels"]'::jsonb,
          '동물 12 (10마다), 레벨 25 (10마다), 바구니 2칸, 꽉 채움, 작물 레벨업 6');
select is(current_setting('q.c2')::jsonb -> 'refused',
          '[{"id": "backgrounds", "why": "not_done"}, {"id": "auto", "why": "not_done"}, {"id": "zzz", "why": "unknown"}]'::jsonb,
          '배경은 앱이 보낸 1 < 5 라 not_done, 자동 수확 없음, 모르는 id');
select is((current_setting('q.c2')::jsonb #>> '{grant,gems}')::int, 87, '보석 5 + 20 + 20 + 30 + 12 (단계 수 x 보석)');
select set_config('q.g2', current_setting('q.c2')::jsonb #>> '{grant,id}', true);
select is(public.quest_claim(null, array['basket_full', 'animals'], null) -> 'refused',
          '[{"id": "basket_full", "why": "claimed"}, {"id": "animals", "why": "not_done"}]'::jsonb,
          '최대 단계까지 받았으면 claimed, 다음 문턱 전이면 not_done');
select is(public.quest_state() -> 'ach',
          '{"keys": 31000, "animals": 10, "backgrounds": 0, "level": 20, "auto": 0, "basket": 2, "basket_full": 1, "crop_levels": 6}'::jsonb,
          'upto 는 받은 데까지의 진행도 값 (단계 번호가 아님)');

-- ---------- A: 알림 ----------
select is(public.quest_ack(array[current_setting('q.g1')::bigint, 999999999]), 1, '내 grant 만 알림');
select is(public.quest_ack(array[current_setting('q.g1')::bigint]), 0, '이미 알린 grant 는 다시 세지 않음');
select is(public.quest_state() -> 'pending', jsonb_build_array(jsonb_build_object('id', current_setting('q.g2')::bigint, 'gems', 87)),
          '알린 grant 는 pending 에서 빠짐');
select is(public.quest_ack(null), 0, '빈 목록');
reset role;
select ok((select delivered_at from public.quest_grants where id = current_setting('q.g1')::bigint) is not null, 'delivered_at 을 채움');

-- ---------- B: 기록 없음 / C: 날짜 다름 / 인자 ----------
select set_config('request.jwt.claims', '{"sub":"b2700000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.quest_claim(array['login'], null) $$, 'P0001', 'quest_no_save', '서버 기록이 없으면 받지 못함');
select is(public.quest_state() -> 'ach', '{}'::jsonb, '기록이 없으면 타자 도전과제도 아직 채우지 않음');
select throws_ok($$ select public.quest_claim(null, null, '[1]') $$, 'P0001', 'quest_invalid', 'p_progress 가 객체가 아니면 거절');
select throws_ok($$ select public.quest_claim((select array_agg('x' || i) from generate_series(1, 65) i), null) $$,
                 'P0001', 'quest_invalid', 'id 가 64개보다 많으면 거절');
reset role;
select set_config('request.jwt.claims', '{"sub":"c2700000-0000-0000-0000-00000000000c","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.quest_claim(array['login'], null) $$, 'P0001', 'quest_day',
                 '올라온 농장의 quest.day 가 오늘이 아니면 일일은 받지 못함');
select is(public.quest_claim(null, array['animals']) -> 'refused', '[{"id": "animals", "why": "not_done"}]'::jsonb,
          '도전과제만 받을 때는 날짜를 보지 않음');
reset role;

-- ---------- 관리 ----------
select set_config('request.jwt.claims', '{"sub":"a2700000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.admin_set_quests('{}') $$, 'P0001', 'not_admin', '일반 사용자는 설정을 못 바꿈');
reset role;
-- 바꿀 설정: 수확(daily 6) 숨김, 동물 모으기(achievements 8, 이슈 #256 순서) step 10 -> 5
select set_config('q.new', jsonb_set(jsonb_set(public.quest_config() - 'sets', '{daily,6,hidden}', 'true'), '{achievements,8,step}', '5')::text, true);
select set_config('q.retype', jsonb_set(public.quest_config() - 'sets', '{daily,1,type}', '"sell"')::text, true);
update mark set v = pg_temp.head();
select set_config('request.jwt.claims', '{"sub":"a2700000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.admin_set_quests('{"daily": [{"id": "x", "type": "gacha", "name": "x", "target": 0, "gems": 1}]}') $$,
                 'P0001', 'quest_config_invalid', '범위 밖 줄이 있으면 거절 (빼고 쓰지 않음)');
select throws_ok($$ select public.admin_set_quests('{"daily": []}') $$, 'P0001', 'quest_config_invalid', '있던 줄을 지우면 거절 (숨김을 씀)');
select throws_ok($$ select public.admin_set_quests(current_setting('q.retype')::jsonb) $$, 'P0001', 'quest_config_invalid',
                 '있던 줄의 종류를 바꾸면 거절');
select throws_ok($$ select public.admin_set_quests('{"foo": 1}') $$, 'P0001', 'quest_config_invalid', '모르는 칸 거절');
select throws_ok($$ select public.admin_set_quests('[1]') $$, 'P0001', 'quest_config_invalid', '객체가 아니면 거절');
select is(public.admin_set_quests(current_setting('q.new')::jsonb), current_setting('q.new')::jsonb, '바꾼 설정 전체를 돌려줌');
select is(public.admin_set_quests('{"weekly": []}') -> 'achievements', current_setting('q.new')::jsonb -> 'achievements',
          '보내지 않은 칸은 지금 그대로');
reset role;
select ok(pg_temp.head() > (select v from mark), '퀘스트 설정을 바꾸면 정책 번호가 오름');
select ok(exists (select 1 from public.admin_log where action = 'quests'), '관리 기록을 남김');
set local role anon;
select is(public.quest_config() #>> '{achievements,8,step}', '5', '바뀐 설정을 누구나 읽음');
reset role;
select throws_ok($$ update public.app_config set value = repeat('x', 8193) where key = 'quests' $$, '23514', null,
                 'quests 설정도 8192자는 넘지 못함');

-- ---------- 바뀐 설정으로 받기: 숨김, step 바꾼 뒤, 진행도가 내려간 뒤 ----------
select set_config('request.jwt.claims', '{"sub":"a2700000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select is(public.quest_claim(array['harvest'], null) -> 'refused', '[{"id": "harvest", "why": "hidden"}]'::jsonb, '숨긴 퀘스트는 hidden');
select is(public.quest_claim(null, array['animals']) -> 'refused', '[{"id": "animals", "why": "not_done"}]'::jsonb,
          'step 10 -> 5: upto 10 이고 12마리면 다음 문턱 15 전');
reset role;
update public.saves set farm = jsonb_set(farm, '{animals}', (farm -> 'animals') || '{"b1": 1, "b2": 1, "b3": 1}'::jsonb), level = 5
 where user_id = 'a2700000-0000-0000-0000-00000000000a';
set local role authenticated;
select set_config('q.c3', public.quest_claim(null, array['animals', 'level'])::text, true);
select is(current_setting('q.c3')::jsonb - 'grant', '{"done": ["animals"], "refused": [{"id": "level", "why": "not_done"}]}'::jsonb,
          '15마리면 한 단계. 레벨이 25 -> 5 로 내려가면 지난 upto 20 을 넘어야 다음 단계');
select is(current_setting('q.c3')::jsonb #>> '{grant,gems}', '5', '동물 한 단계 = 보석 5');
select is(public.quest_state() -> 'ach' -> 'animals', '15'::jsonb, '새 upto = 15');

-- ---------- 오락실 판 보석 없애기 (20261231000001) ----------
select ok(set_config('q.run', public.arcade_start('whack') ->> 'run_id', true) is not null, '두더지 판 시작');
reset role;
update public.arcade_runs set started_at = now() - interval '60 seconds' where id = current_setting('q.run')::bigint;
set local role authenticated;
select set_config('q.fin', public.arcade_finish(current_setting('q.run')::bigint, 1500, '{"hits": 20, "taps": 25, "stage": 3}')::text, true);
select is(current_setting('q.fin')::jsonb ->> 'gems', '0', '판 보석은 0');
select is(current_setting('q.fin')::jsonb ->> 'runs_today', '3', 'runs_today: 오늘 센 판 2 + 이 판');
reset role;
select is(public.arcade_config() ->> 'daily_cap', '0', '오락실 설정의 하루 상한 0 (예전 앱의 오프라인 판도 0)');

select * from finish();
rollback;
