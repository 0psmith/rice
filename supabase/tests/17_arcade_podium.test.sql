-- 오락실 주간 보상 1~3등, 지난 주 podium, 우편함(arcade_mailbox), 보상 순서 (20261218000000_arcade_podium.sql). 실행: npx supabase test db
-- 있던 정산 줄을 podium 으로 채우는 것은 마이그레이션 전 데이터가 있어야 해서 여기서는 보지 않습니다(PR에서 따로 확인).
begin;
create extension if not exists pgtap with schema extensions;
select plan(23);
delete from public.app_config where key = 'min_app_version';

create function pg_temp.wk(n int) returns date language sql as $$ select r.d_from from private.period_range('week', n) r $$;
select set_config('arc.w1', pg_temp.wk(1)::text, true), set_config('arc.w2', pg_temp.wk(2)::text, true),
       set_config('arc.end', ((pg_temp.wk(0) + 7)::timestamp at time zone 'Asia/Seoul')::text, true);

insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a1700000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a17@test.local', now(), now()),
  ('b1700000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b17@test.local', now(), now()),
  ('c1700000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c17@test.local', now(), now()),
  ('d1700000-0000-0000-0000-00000000000d', 'authenticated', 'authenticated', 'd17@test.local', now(), now()),
  ('a1700000-0000-0000-0000-0000000000ad', 'authenticated', 'authenticated', 'ad17@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a1700000-0000-0000-0000-00000000000a', 'Pod1', 'user'),
  ('b1700000-0000-0000-0000-00000000000b', 'Pod2', 'user'),
  ('c1700000-0000-0000-0000-00000000000c', 'Pod3', 'user'),
  ('d1700000-0000-0000-0000-00000000000d', 'Pod4', 'user'),
  ('a1700000-0000-0000-0000-0000000000ad', 'PodAdm', 'admin');

-- ---------- 설정과 등수 보상 ----------
select is(public.arcade_config() ->> 'weekly_bonus_2', '30', '2등 보상 기본값');
select is(public.arcade_config() ->> 'weekly_bonus_3', '15', '3등 보상 기본값');
update public.app_config set value = (private.arcade_cfg() || '{"weekly_bonus": 10, "weekly_bonus_2": 30, "weekly_bonus_3": 40}')::text
 where key = 'arcade';
select is(array[private.arcade_prize(1), private.arcade_prize(2), private.arcade_prize(3), private.arcade_prize(4)], array[10, 10, 10, 0],
          '저장된 값이 순서를 어겨도 윗 등수보다 많이 주지 않고, 4등은 0');
update public.app_config set value = (private.arcade_cfg() || '{"weekly_bonus": 50, "weekly_bonus_2": 30, "weekly_bonus_3": 0}')::text
 where key = 'arcade';

-- 2주 전: 300, 200, 200, 100 (동점 2등 둘, 4등 보상 없음). 지난 주: 90, 80, 70 (3등 보상 0)
insert into public.arcade_runs (user_id, game, started_at, ended_at, seconds, score, week, status) values
  ('a1700000-0000-0000-0000-00000000000a', 'word_rain', now(), now(), 60, 300, pg_temp.wk(2), 'done'),
  ('b1700000-0000-0000-0000-00000000000b', 'word_rain', now(), now(), 60, 200, pg_temp.wk(2), 'done'),
  ('c1700000-0000-0000-0000-00000000000c', 'word_rain', now(), now(), 60, 200, pg_temp.wk(2), 'done'),
  ('d1700000-0000-0000-0000-00000000000d', 'word_rain', now(), now(), 60, 100, pg_temp.wk(2), 'done'),
  ('a1700000-0000-0000-0000-00000000000a', 'word_rain', now(), now(), 60, 90, pg_temp.wk(1), 'done'),
  ('b1700000-0000-0000-0000-00000000000b', 'word_rain', now(), now(), 60, 80, pg_temp.wk(1), 'done'),
  ('c1700000-0000-0000-0000-00000000000c', 'word_rain', now(), now(), 60, 70, pg_temp.wk(1), 'done');

-- ---------- 우편함: 받은 것도 남음 ----------
select set_config('request.jwt.claims', '{"sub":"c1700000-0000-0000-0000-00000000000c","role":"authenticated"}', true);
set local role authenticated;
select is(jsonb_array_length(public.arcade_mailbox()), 1, 'Pod3 우편 하나 (2주 전 2등, 지난 주 3등은 보상 0)');
select is((public.arcade_mailbox() -> 0) - 'id',
          jsonb_build_object('game', 'word_rain', 'week', current_setting('arc.w2'), 'rank', 2, 'gems', 30, 'claimed_at', null),
          '동점 2등은 2등 보상');
select is((public.arcade_inbox() -> 0 ->> 'rank')::int, 2, '예전 arcade_inbox 에도 등수');
select is(public.arcade_claim(array[(public.arcade_mailbox() -> 0 ->> 'id')::bigint]), 1, '받기');
select ok(jsonb_array_length(public.arcade_mailbox()) = 1 and public.arcade_mailbox() -> 0 ->> 'claimed_at' is not null,
          '받은 우편도 우편함에 남고 받은 때가 생김');
select is(public.arcade_inbox(), '[]'::jsonb, '예전 arcade_inbox 는 받지 않은 것만');
reset role;

-- ---------- 정산 결과 ----------
select is((select count(*)::int from public.arcade_inbox where user_id = 'd1700000-0000-0000-0000-00000000000d'), 0, '4등은 우편 없음');
select is((select count(*)::int from public.arcade_inbox where week = pg_temp.wk(1) and rank = 3), 0, '보상 0 인 등수는 우편 없음');
select is((select array_agg((e ->> 'rank')::int order by (e ->> 'rank')::int, e ->> 'user_id')
             from public.arcade_weeks w, jsonb_array_elements(w.podium) e where w.week = pg_temp.wk(2)),
          array[1, 2, 2], '2주 전 podium: 1등, 동점 2등 둘 (4등은 없음)');
select ok((select podium from public.arcade_weeks where week = pg_temp.wk(1)) @> '[{"rank": 3, "gems": 0, "score": 70}]'::jsonb,
          '보상 0 인 등수도 podium 에는 남음');
select is((select winner::text from public.arcade_weeks where week = pg_temp.wk(1)), 'a1700000-0000-0000-0000-00000000000a',
          '예전 칸 winner 는 그대로 1등');

-- ---------- 순위: 지난 주 podium 과 주 끝 ----------
select set_config('request.jwt.claims', '{"sub":"a1700000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select is(public.arcade_board('word_rain') -> 'last_podium',
          '[{"rank": 1, "nickname": "Pod1", "score": 90, "gems": 50}, {"rank": 2, "nickname": "Pod2", "score": 80, "gems": 30},
            {"rank": 3, "nickname": "Pod3", "score": 70, "gems": 0}]'::jsonb, '지난 주 1~3등과 받은 보석');
select is(public.arcade_board('word_rain') -> 'last', '{"nickname": "Pod1", "score": 90}'::jsonb, '예전 칸 last 는 그대로');
select is((public.arcade_board('word_rain') ->> 'ends_at')::timestamptz, current_setting('arc.end')::timestamptz,
          '이번 주 끝은 다음 월요일 0시 (한국 시간)');
select is(jsonb_array_length(public.arcade_mailbox()), 2, 'Pod1 우편 둘 (2주 전·지난 주 1등)');
select ok((public.arcade_mailbox() -> 0 ->> 'id')::bigint > (public.arcade_mailbox() -> 1 ->> 'id')::bigint, '최근 우편이 위');
reset role;

-- ---------- 관리: 1등 >= 2등 >= 3등 ----------
select set_config('request.jwt.claims', '{"sub":"a1700000-0000-0000-0000-0000000000ad","role":"authenticated"}', true);
set local role authenticated;
select throws_ok($$ select public.admin_arcade_config('{"weekly_bonus_2": 60}') $$, 'P0001', 'arcade_config_invalid',
                 '2등 보상이 1등보다 많으면 거절');
select is(public.admin_arcade_config('{"weekly_bonus_2": 40, "weekly_bonus_3": 10}') ->> 'weekly_bonus_2', '40', '순서가 맞으면 바뀜');
reset role;

-- ---------- 권한 ----------
set local role anon;
select throws_ok($$ select public.arcade_mailbox() $$, '42501', null, '로그인 안 하면 우편함을 못 읽음');
reset role;
set local role authenticated;
select throws_ok($$ select private.arcade_prize(1) $$, '42501', null, '등수 보상 함수는 직접 못 부름');
reset role;

select * from finish();
rollback;
