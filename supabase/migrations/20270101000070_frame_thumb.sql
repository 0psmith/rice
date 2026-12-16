-- 테두리 도감 그림 (이슈 #266): 서버 콘텐츠 종류 'frame' 에 선택 칸 'thumb' 을 더함. 설계: docs/plans/2026-12-13-테두리.md 의 "변경: 도감 그림"
--
-- private.content_slots (20270101000030_frame.sql) 의 'frame' 만 바뀜. 그림 크기(정사각형 64·128px)는 앱(core/content.py)이 봄.
--
-- 먼저 올려도 해롭지 않음 (있는 행은 바뀌지 않음). 다만 2.14.1 이하 앱은 모르는 칸이 있는 행을 통째로 건너뛰어 그 테두리를 숨기므로,
-- 도감 그림은 이 칸을 아는 앱을 게시하고 min_app_version 을 올린 뒤에 등록합니다.
create or replace function private.content_slots(k text)
returns text[]
language sql immutable set search_path = ''
as $$
  select case k
    when 'skin' then array['normal', 'mini']
    when 'effect' then array['normal', 'mini']
    when 'font' then array['font']
    when 'crop' then array['seed', 'growing', 'harvest']
    when 'frame' then array['frame', 'thumb']
    else array[]::text[] end
$$;
