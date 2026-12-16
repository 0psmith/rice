-- 테두리 (20270101000030_frame.sql, 이슈 #222): 서버 콘텐츠 종류 frame(칸·경로), 운영 우편 물건 frame,
-- set_showcase/my_showcase 의 테두리(가진 것·그대로 두기·비우기), friend_farm 의 frame 칸. 실행: npx supabase test db
begin;
create extension if not exists pgtap with schema extensions;
select plan(27);
-- 최소 버전 막기(09)와 상관없는 검사이므로 끔: 이 파일은 버전 없이 기록을 올림
delete from public.app_config where key = 'min_app_version';

-- A: 관리자, 테두리 둘(rainbow, gold) 가짐. B: A 의 친구. C: 테두리 없음
insert into auth.users (id, aud, role, email, created_at, updated_at) values
  ('a3300000-0000-0000-0000-00000000000a', 'authenticated', 'authenticated', 'a33@test.local', now(), now()),
  ('b3300000-0000-0000-0000-00000000000b', 'authenticated', 'authenticated', 'b33@test.local', now(), now()),
  ('c3300000-0000-0000-0000-00000000000c', 'authenticated', 'authenticated', 'c33@test.local', now(), now());
insert into public.profiles (user_id, nickname, role) values
  ('a3300000-0000-0000-0000-00000000000a', 'FrameA', 'admin'),
  ('b3300000-0000-0000-0000-00000000000b', 'FrameB', 'user'),
  ('c3300000-0000-0000-0000-00000000000c', 'FrameC', 'user');
insert into public.saves (user_id, farm, level, total) values
  ('a3300000-0000-0000-0000-00000000000a',
   '{"animals": {"cat": 1}, "crops": [{"id": "쌀", "level": 3}], "frames": ["rainbow", "gold", 7]}', 5, 1000),
  ('b3300000-0000-0000-0000-00000000000b', '{"animals": {"dog": 1}, "frames": "rainbow"}', 2, 100),
  ('c3300000-0000-0000-0000-00000000000c', '{"animals": {"cat": 1}}', 2, 100);
insert into public.friendships (requester, addressee, status) values
  ('a3300000-0000-0000-0000-00000000000a', 'b3300000-0000-0000-0000-00000000000b', 'accepted');

-- ---------- 서버 콘텐츠: 종류 frame ----------
select set_config('request.jwt.claims', '{"sub":"a3300000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ insert into public.content (kind, id, data, files) values
  ('frame', 'rainbow', '{"name": "무지개"}',
   '{"frame": {"path": "frame/rainbow/frame_0123abcd.png", "sha": "x", "w": 462, "h": 240}}') $$,
  '관리자는 테두리를 만듦');
select throws_ok($$ insert into public.content (kind, id, data, files) values
  ('frame', 'bad', '{}', '{"normal": {"path": "frame/bad/a.png"}}') $$, 'P0001', 'content_invalid', '테두리에 없는 칸');
select throws_ok($$ insert into public.content (kind, id, data, files) values
  ('frame', 'bad', '{}', '{"frame": {"path": "skin/bad/a.png"}}') $$, 'P0001', 'content_invalid', '다른 종류 폴더');
select lives_ok($$ update public.content set files = files ||
   '{"thumb": {"path": "frame/rainbow/thumb_0123abcd.png", "sha": "y", "w": 128, "h": 128}}'
   where kind = 'frame' and id = 'rainbow' $$, '도감 그림을 더함');
select throws_ok($$ insert into public.content (kind, id, data, files) values
  ('skin', 'bad', '{}', '{"thumb": {"path": "skin/bad/a.png"}}') $$, 'P0001', 'content_invalid', '다른 종류에는 도감 그림 칸이 없음');
reset role;
select ok(private.content_path_ok('frame/rainbow/frame_0123abcd.png'), '버킷 경로 frame/<id>/<파일>');
select is(private.content_slots('frame'), array['frame', 'thumb'], '칸은 frame 과 도감 그림 thumb (20270101000070_frame_thumb.sql)');
select is(private.content_slots('skin'), array['normal', 'mini'], '다른 종류의 칸은 그대로');
select ok(private.content_path_ok('skin/sakura/a.png'), '예전 종류 경로도 그대로');

-- ---------- 운영 우편 물건 ----------
select ok(private.mail_items_ok('[{"kind": "frame", "id": "rainbow", "n": 1}]'), '우편 물건 종류 frame');
select ok(not private.mail_items_ok('[{"kind": "frames", "id": "rainbow", "n": 1}]'), '모르는 종류는 여전히 거절');
select set_config('request.jwt.claims', '{"sub":"a3300000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
set local role authenticated;
select lives_ok($$ select public.admin_send_mail('테두리 선물', '', 0, 0, array['FrameC'], false, null,
                                                 '[{"kind": "frame", "id": "rainbow", "n": 1}]') $$,
                '관리자는 테두리를 우편으로 보냄');

-- ---------- 대표에 테두리 ----------
select is(public.my_showcase(), '{"crop": null, "animals": [], "frame": null}'::jsonb, '정하지 않았으면 frame 도 null');
select throws_ok($$ select public.set_showcase(null, '{}', 'BAD ID') $$, 'P0001', 'showcase_invalid', '테두리 id 모양');
select throws_ok($$ select public.set_showcase(null, '{}', 'silver') $$, 'P0001', 'showcase_not_owned', '없는 테두리');
select is(public.set_showcase(null, '{}', 'rainbow'), '{"crop": null, "animals": [], "frame": "rainbow"}'::jsonb,
          '테두리만 골라도 저장');
select is(public.set_showcase('쌀', array['cat']), '{"crop": "쌀", "animals": ["cat"], "frame": "rainbow"}'::jsonb,
          '테두리를 보내지 않으면(예전 앱) 저장된 테두리 그대로');
select is(public.my_showcase() ->> 'frame', 'rainbow', 'my_showcase 로 테두리를 읽음');
select is(public.set_showcase('쌀', array['cat'], 'gold') ->> 'frame', 'gold', '다른 테두리로 바꿈');
select is(public.set_showcase('쌀', array['cat'], '') ->> 'frame', null, '빈 글자면 테두리 없음');
select is(public.set_showcase('쌀', array['cat'], 'rainbow') ->> 'frame', 'rainbow', '다시 고름');

-- ---------- 친구가 봄 ----------
select set_config('request.jwt.claims', '{"sub":"b3300000-0000-0000-0000-00000000000b","role":"authenticated"}', true);
select is(public.friend_farm('a3300000-0000-0000-0000-00000000000a') ->> 'frame', 'rainbow', '친구 카드에 고른 테두리');
select ok(public.friend_farm('b3300000-0000-0000-0000-00000000000b') ? 'frame', '대표가 없어도 frame 칸은 있음');
select is(public.friend_farm('b3300000-0000-0000-0000-00000000000b') ->> 'frame', null, '대표가 없으면 frame 은 null');

-- ---------- 테두리를 더는 가지지 않음 (기록이 바뀜) ----------
reset role;
update public.saves set farm = '{"animals": {"cat": 1}, "crops": [{"id": "쌀", "level": 3}], "frames": ["gold"]}'
 where user_id = 'a3300000-0000-0000-0000-00000000000a';
set local role authenticated;
select is(public.friend_farm('a3300000-0000-0000-0000-00000000000a') ->> 'frame', null, '없어진 테두리는 보이지 않음');

-- ---------- 비우기: 작물·동물·테두리가 모두 비어야 줄을 지움 ----------
select set_config('request.jwt.claims', '{"sub":"a3300000-0000-0000-0000-00000000000a","role":"authenticated"}', true);
select is(public.set_showcase(null, '{}'), '{"crop": null, "animals": [], "frame": "rainbow"}'::jsonb,
          '작물·동물만 비우면 저장된 테두리는 남음 (가진 것 검사는 새로 보낸 테두리만)');
select is(public.set_showcase(null, '{}', ''), '{"crop": null, "animals": [], "frame": null}'::jsonb,
          '모두 비우면 정하지 않은 사람');

select * from finish();
rollback;
