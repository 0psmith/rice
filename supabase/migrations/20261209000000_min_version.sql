-- 최소 버전 막기: 이 버전보다 낮은 앱은 서버에 기록을 올리지 못합니다 (읽기는 그대로).
-- 설계: docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md 의 "변경: 최소 버전 막기"
--
-- - app_config 의 'min_app_version' (처음 2.6.0: 매크로 막기가 들어간 버전). 바꾸려면 이 값만 고칩니다 (주인·에이전트가 SQL 로).
-- - 거절은 20261205000000_save_version_guard.sql 과 같은 오류 'save_version_older' (detail = 최소 버전)를 씁니다.
--   2.4.1 이후의 앱은 이 오류를 받으면 동기화를 멈추고 "쌀먹을 업데이트해 주세요"를 보여 주므로 앱을 고칠 필요가 없습니다.
-- - 막는 것은 사용자가 쓰는 저장(insert, 그리고 농장·총 입력·버전이 바뀐 update)뿐입니다. 켜 있음 알림(touch_save)처럼
--   기록이 그대로인 쓰기와 서버 안의 일(계정 합치기 등, authenticated 가 아님)은 막지 않습니다.
-- - 알고 있는 빈틈: 같이 치는 기기의 우편함(push_presses)은 버전을 모르므로 막지 않습니다. 그 횟수도 속도 기준으로 매크로 의심 표시는 됨.

-- ---------------------------------------------------------------------------
-- 설정 표
-- ---------------------------------------------------------------------------
create table public.app_config (
  key        text primary key,
  value      text not null,
  updated_at timestamptz not null default now(),
  constraint app_config_text_length check (char_length(key) between 1 and 64 and char_length(value) <= 256)
);
alter table public.app_config enable row level security;
revoke all on public.app_config from anon, authenticated;
grant select, insert, update, delete on public.app_config to service_role;
grant select on public.app_config to authenticated;          -- 나중에 앱이 "업데이트가 필요해요"를 미리 알 수 있게 (비밀 없음)
create policy "app_config: 로그인한 사람은 읽기" on public.app_config for select to authenticated using (true);

insert into public.app_config (key, value) values ('min_app_version', '2.6.0');

-- ---------------------------------------------------------------------------
-- 저장 막기
-- ---------------------------------------------------------------------------
create function private.saves_min_version()
returns trigger
language plpgsql security definer set search_path = ''
as $$
declare
  min_v text;
  new_v int[];
begin
  if coalesce(auth.role(), '') <> 'authenticated' then
    return new;
  end if;
  if tg_op = 'UPDATE' and new.farm is not distinct from old.farm and new.total is not distinct from old.total
     and new.app_version is not distinct from old.app_version then
    return new;
  end if;
  select c.value into min_v from public.app_config c where c.key = 'min_app_version';
  if min_v is null or private.version_parts(min_v) is null then
    return new;
  end if;
  new_v := private.version_parts(new.app_version);
  if new_v is null or new_v < private.version_parts(min_v) then
    raise exception 'save_version_older'
      using errcode = 'P0001', detail = min_v,
            hint = '이 버전으로는 기록을 올릴 수 없어요. 앱을 업데이트해 주세요.';
  end if;
  return new;
end
$$;

create trigger saves_min_version
  before insert or update on public.saves
  for each row execute function private.saves_min_version();

revoke all on function private.saves_min_version() from public, anon, authenticated;
