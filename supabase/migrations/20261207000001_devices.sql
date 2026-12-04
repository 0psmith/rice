-- 로그인한 기기의 앱 버전 기록 (주 기기와 같이 치는 기기 모두). 화면은 없고, 주인이 SQL 로 봅니다.
-- 설계: docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md 의 "변경: 기기 버전 기록", 앱 쪽: src/ssalmeok/net/account.py
--
-- - 로그인한 앱만 report_device 로 알립니다: 켜서 로그인(또는 로그인 되살리기)한 뒤 한 번, 켜 있는 동안 1시간에 한 번까지.
--   로그인하지 않은 앱은 지금처럼 서버에 아무것도 보내지 않습니다.
-- - 보내는 것: 기기 id(sync.json 의 것), 기기 이름, 앱 버전, 운영체제(windows/mac 등), 판(installed/portable/source/mac).
-- - 한 사람, 한 기기에 한 줄. 한 사람의 기기 줄은 20개까지: 새 기기가 오면 가장 오래 보지 못한 줄을 지웁니다.
-- 오류는 지금처럼 errcode P0001 과 짧은 영어 코드(message)입니다. 목록은 docs/online-setup.md 의 "오류 코드".
-- 예전 앱(2.5.1 까지)은 이 함수를 부르지 않으므로 그대로 씁니다.

-- ---------------------------------------------------------------------------
-- devices: 기기마다 한 줄
-- ---------------------------------------------------------------------------
create table public.devices (
  user_id     uuid not null references auth.users (id) on delete cascade,
  device_id   text not null,
  device_name text,
  app_version text,
  os          text,                           -- 'windows' / 'mac' / 그 밖은 sys.platform
  edition     text,                           -- 'installed' / 'portable' / 'source' / 'mac' (update/updater.py 의 edition)
  first_seen  timestamptz not null default now(),
  last_seen   timestamptz not null default now(),
  primary key (user_id, device_id),
  constraint devices_text_length check (
    char_length(device_id) between 1 and 100
    and coalesce(char_length(device_name), 0) <= 100
    and coalesce(char_length(app_version), 0) <= 32
    and coalesce(char_length(os), 0) <= 16
    and coalesce(char_length(edition), 0) <= 16)
);

alter table public.devices enable row level security;
revoke all on public.devices from anon, authenticated;
grant select, insert, update, delete on public.devices to service_role;
-- 읽기만 본인 줄. 쓰기는 report_device(SECURITY DEFINER)로만.
grant select on public.devices to authenticated;
create policy "devices: 본인 것만 읽기" on public.devices
  for select to authenticated using (user_id = (select auth.uid()));

-- ---------------------------------------------------------------------------
-- RPC
-- ---------------------------------------------------------------------------

-- 이 기기의 앱 버전 등을 알립니다 (있으면 고치고 없으면 넣음, last_seen 은 지금).
-- 기기 id 가 없거나 1~100자가 아니면 device_invalid, 버전·운영체제·판이 너무 길면 device_info_invalid.
-- 기기 이름은 push_presses 처럼 100자로 자릅니다. null 로 보낸 칸은 전에 받은 값을 그대로 둡니다.
create function public.report_device(p_device_id text, p_device_name text, p_app_version text, p_os text,
                                     p_edition text)
returns void
language plpgsql security definer set search_path = ''
as $$
declare
  me uuid := auth.uid();
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if p_device_id is null or char_length(p_device_id) not between 1 and 100 then
    raise exception 'device_invalid' using errcode = 'P0001';
  end if;
  if coalesce(char_length(p_app_version), 0) > 32 or coalesce(char_length(p_os), 0) > 16
     or coalesce(char_length(p_edition), 0) > 16 then
    raise exception 'device_info_invalid' using errcode = 'P0001';
  end if;

  if not exists (select 1 from public.devices d where d.user_id = me and d.device_id = p_device_id) then
    delete from public.devices d
     where d.user_id = me
       and d.device_id in (select x.device_id from public.devices x
                            where x.user_id = me
                            order by x.last_seen desc, x.device_id
                            offset 19);
  end if;

  insert into public.devices as d (user_id, device_id, device_name, app_version, os, edition)
  values (me, p_device_id, left(p_device_name, 100), p_app_version, p_os, p_edition)
  on conflict (user_id, device_id) do update
    set device_name = coalesce(excluded.device_name, d.device_name),
        app_version = coalesce(excluded.app_version, d.app_version),
        os = coalesce(excluded.os, d.os),
        edition = coalesce(excluded.edition, d.edition),
        last_seen = now();
end
$$;

-- ---------------------------------------------------------------------------
-- 함수 실행 권한
-- ---------------------------------------------------------------------------
revoke all on function public.report_device(text, text, text, text, text) from public, anon, authenticated;
grant execute on function public.report_device(text, text, text, text, text) to authenticated;
