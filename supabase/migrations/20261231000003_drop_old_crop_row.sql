-- 레벨디자인 v2 (이슈 #153): 서버 콘텐츠의 예전 고구마 작물 행을 지웁니다.
--
-- 2.12 까지는 고구마(sweetpotato)가 서버에만 있는 작물이었고 v1 숫자(해금 90, 가격 6,100,000, 20레벨)로 들어 있습니다.
-- v2 에서는 고구마가 앱 내장 작물(해금 40, 50레벨)이 되었는데, 같은 kind·id 면 서버 행이 이기므로(core/content.py)
-- 이 행이 남아 있으면 새 앱에서도 고구마만 예전 숫자가 됩니다. 콘텐츠 관리 창은 지우지 못하고(숨기면 내장도 숨겨짐) 여기서 지웁니다.
--
-- 올리는 때: 새 버전 태그 바로 전 (20261231000001_arcade_no_gems 와 같이). 먼저 올리면 2.12 앱에서 고구마가 사라짐
-- (농장 기록은 남고 화면에만 안 보임). 태그 뒤 min_app_version 을 올리면 예전 앱은 막힙니다.
-- 저장소 버킷의 그림 파일은 그대로 둡니다 (참조만 없어짐).

delete from public.content where kind = 'crop' and id = 'sweetpotato';

-- 줄을 지우는 것은 정책 번호 트리거(insert·update)에 걸리지 않으므로 직접 올려 켜 있는 앱이 콘텐츠를 다시 받게 합니다.
update public.policy_head_state set version = version + 1, changed_at = now() where id = 1;
