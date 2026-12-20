-- 순위 1~5위 농장은 친구가 아니어도 보기 (20270101000091_top_farm.sql, 이슈 #286): 누적·오늘·이번 주·이번 달 전체 순위 1~5위,
-- 같은 순위 겹침, 순위 공개를 끈 사람·의심 표시 제외, 6위 밖은 not_friend, '친구농장 구경해보기' 표시는 친구 농장만.
-- 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(16);

-- 다른 데이터와 섞이지 않게 순위 요약을 비움 (끝에 rollback)
delete from public.stats;
delete from public.stats_daily;

-- 누적: T1~T4 (레벨 50~47), T5·T6 (같은 레벨·같은 입력이라 둘 다 5위), T7 (7위). 그보다 위에 순위 공개를 끈 P 와 의심 표시 X.
-- 기간: D 는 레벨 1(누적 밖)이지만 오늘 친 수 1등, W 는 레벨 1 이고 40일 전에만 침(오늘·이번 주·이번 달 밖).
-- V 는 보는 사람(아무와도 친구 아님, 레벨 1), F 는 V 의 친구(레벨 1)
insert into auth.users (id, aud, role, email, created_at, updated_at)
select ('a3800000-0000-0000-0000-0000000000' || k)::uuid, 'authenticated', 'authenticated', 'top' || k || '@test.local', now(), now()
  from unnest(array['01', '02', '03', '04', '05', '06', '07', '0b', '0c', '0d', '0e', '0f', '10']) k;
insert into public.profiles (user_id, nickname, public_rank) values
  ('a3800000-0000-0000-0000-000000000001', 'TopT1', true),
  ('a3800000-0000-0000-0000-000000000002', 'TopT2', true),
  ('a3800000-0000-0000-0000-000000000003', 'TopT3', true),
  ('a3800000-0000-0000-0000-000000000004', 'TopT4', true),
  ('a3800000-0000-0000-0000-000000000005', 'TopT5', true),
  ('a3800000-0000-0000-0000-000000000006', 'TopT6', true),
  ('a3800000-0000-0000-0000-000000000007', 'TopT7', true),
  ('a3800000-0000-0000-0000-00000000000b', 'TopP', false),
  ('a3800000-0000-0000-0000-00000000000c', 'TopX', true),
  ('a3800000-0000-0000-0000-00000000000d', 'TopD', true),
  ('a3800000-0000-0000-0000-00000000000e', 'TopW', true),
  ('a3800000-0000-0000-0000-00000000000f', 'TopV', true),
  ('a3800000-0000-0000-0000-000000000010', 'TopF', true);
insert into public.stats (user_id, nickname, level, total, animal_count, animals, skin, flagged) values
  ('a3800000-0000-0000-0000-000000000001', 'TopT1', 50, 100, 1, '{cat}', 'green', false),
  ('a3800000-0000-0000-0000-000000000002', 'TopT2', 49, 100, 0, '{}', 'green', false),
  ('a3800000-0000-0000-0000-000000000003', 'TopT3', 48, 100, 0, '{}', 'green', false),
  ('a3800000-0000-0000-0000-000000000004', 'TopT4', 47, 100, 0, '{}', 'green', false),
  ('a3800000-0000-0000-0000-000000000005', 'TopT5', 46, 100, 0, '{}', 'green', false),
  ('a3800000-0000-0000-0000-000000000006', 'TopT6', 46, 100, 0, '{}', 'green', false),
  ('a3800000-0000-0000-0000-000000000007', 'TopT7', 45, 100, 0, '{}', 'green', false),
  ('a3800000-0000-0000-0000-00000000000b', 'TopP', 99, 100, 0, '{}', 'green', false),
  ('a3800000-0000-0000-0000-00000000000c', 'TopX', 98, 100, 0, '{}', 'green', true),
  ('a3800000-0000-0000-0000-00000000000d', 'TopD', 1, 10, 0, '{}', 'green', false),
  ('a3800000-0000-0000-0000-00000000000e', 'TopW', 1, 10, 0, '{}', 'green', false),
  ('a3800000-0000-0000-0000-00000000000f', 'TopV', 1, 10, 0, '{}', 'green', false),
  ('a3800000-0000-0000-0000-000000000010', 'TopF', 1, 10, 0, '{}', 'green', false);
insert into public.stats_daily (user_id, day, presses) values
  ('a3800000-0000-0000-0000-00000000000d', private.kst_today(), 1000),
  ('a3800000-0000-0000-0000-00000000000e', private.kst_today() - 40, 5000);
insert into public.friendships (requester, addressee, status) values
  ('a3800000-0000-0000-0000-00000000000f', 'a3800000-0000-0000-0000-000000000010', 'accepted');

-- ---------- 도우미 ----------
select ok(private.in_top_ranks('a3800000-0000-0000-0000-000000000001', 5), '누적 1위는 상위 5위 안');
select ok(private.in_top_ranks('a3800000-0000-0000-0000-000000000006', 5), '같은 순위로 겹친 5위도 안 (화면 순위 숫자와 같음)');
select ok(not private.in_top_ranks('a3800000-0000-0000-0000-000000000007', 5), '7위는 밖');
select ok(not private.in_top_ranks('a3800000-0000-0000-0000-00000000000b', 5), '순위 공개를 끈 사람은 레벨이 높아도 밖');
select ok(not private.in_top_ranks('a3800000-0000-0000-0000-00000000000c', 5), '의심 표시가 있는 사람은 밖');
select ok(private.in_top_ranks('a3800000-0000-0000-0000-00000000000d', 5), '누적 밖이어도 오늘 기간 순위 1위면 안');
select ok(not private.in_top_ranks('a3800000-0000-0000-0000-00000000000e', 5), '지난 기간에만 친 사람은 밖');
select ok(not private.in_top_ranks(null, 5), 'null 은 밖');

-- ---------- V (친구 아님) 가 friend_farm ----------
select set_config('request.jwt.claims', '{"sub":"a3800000-0000-0000-0000-00000000000f","role":"authenticated"}', true);
set local role authenticated;
select is(public.friend_farm('a3800000-0000-0000-0000-000000000001') ->> 'nickname', 'TopT1', '누적 1위 농장은 친구가 아니어도 보임');
select ok(public.friend_farm('a3800000-0000-0000-0000-000000000001')
            ?& array['keys_all', 'clicks_all', 'crop_count', 'skin_count', 'effect_count', 'animals', 'showcase', 'frame',
                     'prestige'],
          '돌려주는 칸은 예전 그대로');
select is(public.friend_farm('a3800000-0000-0000-0000-000000000006') ->> 'nickname', 'TopT6', '겹친 5위 농장도 보임');
select is(public.friend_farm('a3800000-0000-0000-0000-00000000000d') ->> 'nickname', 'TopD', '오늘 기간 순위 1위 농장도 보임');
select throws_ok($$ select public.friend_farm('a3800000-0000-0000-0000-000000000007') $$, 'P0001', 'not_friend',
                 '5위 밖 모르는 사람 농장은 지금처럼 못 봄');
select throws_ok($$ select public.friend_farm('a3800000-0000-0000-0000-00000000000b') $$, 'P0001', 'not_friend',
                 '순위 공개를 끈 사람 농장은 친구만');
reset role;
select is((select count(*) from public.quest_marks m where m.user_id = 'a3800000-0000-0000-0000-00000000000f')::int, 0,
          '상위 농장만 본 것은 친구농장 구경으로 세지 않음');

-- ---------- 친구 농장을 보면 예전처럼 표시 ----------
select set_config('request.jwt.claims', '{"sub":"a3800000-0000-0000-0000-00000000000f","role":"authenticated"}', true);
set local role authenticated;
select public.friend_farm('a3800000-0000-0000-0000-000000000010');
reset role;
select is((select count(*) from public.quest_marks m
            where m.user_id = 'a3800000-0000-0000-0000-00000000000f' and m.mark = 'friend_visit')::int, 1,
          '친구 농장을 보면 friend_visit 표시');

select * from finish();
rollback;
