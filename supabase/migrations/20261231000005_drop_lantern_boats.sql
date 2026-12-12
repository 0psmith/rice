-- 이슈 #214: 잘못 만든 서버 효과 '조각배와 등불'(lantern_boats) 행을 지웁니다.
--
-- 배경(스킨)으로 넣을 것을 효과로 만들어 숨겨 두었습니다. 콘텐츠 관리 창은 지우지 못하고 숨기기만 하므로 여기서 지웁니다.
-- 같은 id 를 배경(스킨)으로 다시 만들어도 kind 가 달라 겹치지 않습니다.
--
-- 올리는 때: 언제든 (앱 버전과 상관없음). lantern_boats 는 서버에만 있던 id 라 앱 캐시에는 '서버 전용 숨김 항목'으로 남지만
-- 가진 사람이 없으면 어디에도 보이지 않습니다 (docs/plans/2026-12-04-서버-콘텐츠.md "서버 행 지우기").
-- 저장소 버킷의 그림 파일은 그대로 둡니다 (참조만 없어짐).

delete from public.content where kind = 'effect' and id = 'lantern_boats';

-- 줄을 지우는 것은 정책 번호 트리거(insert·update)에 걸리지 않으므로 직접 올려 켜 있는 앱이 콘텐츠를 다시 받게 합니다.
update public.policy_head_state set version = version + 1, changed_at = now() where id = 1;
