-- 이슈 #211: 서버 콘텐츠의 예전 고구마 작물 행을 다시 지웁니다.
--
-- 20261231000003_drop_old_crop_row.sql 로 한 번 지웠지만, 앱 캐시는 서버에서 사라진 항목을 숨김(gone)으로 남겨
-- 같은 kind·id 의 내장 작물(레벨디자인 v2 고구마)을 예전 숫자로 덮어썼습니다. 고친 앱(#211)은 내장에도 있는 id 가
-- 사라지면 내장 모습으로 돌아갑니다 (docs/plans/2026-12-04-서버-콘텐츠.md "서버 행 지우기").
--
-- 올리는 때: 반드시 고친 앱을 게시하고 min_app_version 을 올린 **뒤에**. 고치기 전 앱은 지운 행을 숨김 서버 항목으로
-- 계속 써서 고구마가 예전 숫자로 남으므로, 먼저 올리면 그 앱들은 이미 받아 둔 캐시 때문에 다시 같은 문제를 겪습니다.
-- 행이 이미 없으면 지울 것이 없고 정책 번호만 오릅니다.
-- 저장소 버킷의 그림 파일은 그대로 둡니다 (참조만 없어짐).

delete from public.content where kind = 'crop' and id = 'sweetpotato';

-- 줄을 지우는 것은 정책 번호 트리거(insert·update)에 걸리지 않으므로 직접 올려 켜 있는 앱이 콘텐츠를 다시 받게 합니다.
update public.policy_head_state set version = version + 1, changed_at = now() where id = 1;
