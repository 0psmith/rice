-- 이슈 #209: 서버 효과 '참 잘했어요'(good_stamp)의 썸네일을 시트의 6번째 프레임으로 정합니다.
--
-- 이 효과는 시트 첫 프레임이 비어 있어 마이페이지 도감 효과 탭 칸이 빈 칸으로 보였습니다. 콘텐츠 data 의 선택 칸
-- thumb_frame(1부터, core/content.py)을 6 으로 두면 썸네일이 그 프레임으로 그려집니다. 다른 칸(name, price, fps ...)은 그대로 둡니다.
-- thumb_frame 을 모르는 예전 앱은 이 칸을 무시하고 첫 프레임으로 그립니다 (core/content.py 의 validate 가 아는 칸만 읽음).
-- 행이 없는 데이터베이스(로컬, 새 데이터베이스)에서는 아무것도 하지 않고 실패하지도 않습니다.
--
-- 올리는 때: thumb_frame 을 아는 앱(2.14)을 게시하는 새 버전 태그 바로 전. 먼저 올려도 예전 앱은 무시하니 해롭지는 않습니다.
-- content 쓰기 트리거(private.content_before_write)가 rev 를 올리고 prev 를 남기며 정책 번호도 올리지만,
-- 마이그레이션(관리자 로그인이 아님)은 바로 적용(effective_at = 지금)이라 켜 있는 앱이 곧 다시 받습니다.

do $$
begin
  update public.content
     set data = data || jsonb_build_object('thumb_frame', 6)
   where kind = 'effect' and id = 'good_stamp'
     and data -> 'thumb_frame' is distinct from to_jsonb(6);
  if found then
    -- 쓰기 트리거가 이미 올리지만, 다른 정리 마이그레이션(20261231000003)과 같이 직접 한 번 더 올려 앱이 확실히 다시 받게 합니다.
    update public.policy_head_state set version = version + 1, changed_at = now() where id = 1;
  end if;
end
$$;
