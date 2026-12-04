-- 더 새 버전 앱이 쓴 기록을 예전 버전 앱이 덮어쓰지 못하게 합니다.
-- 예전 앱은 모르는 작물·스킨을 지운 채 올릴 수 있어서, 새 버전에서 산 것이 모든 기기에서 사라질 수 있기 때문입니다.
-- 앱(net/sync.py)도 올리기 전에 확인하지만, 확인과 올리기 사이에 새 버전이 쓴 경우까지 여기서 막습니다.
-- 사용자 요청(authenticated)만 검사하고, 계정 합치기 같은 서버 함수(service_role)는 그대로 둡니다.

-- '2.4', 'v2.4.1' -> {2,4,1}. 버전 모양이 아니면 null
create function private.version_parts(v text)
returns int[]
language sql immutable set search_path = ''
as $$
  select case
    when v ~ '^\s*v?\d+(\.\d+){0,2}\s*$'
    then (select array_agg(p::int order by i) || array_fill(0, array[3 - count(*)::int])
            from unnest(string_to_array(regexp_replace(trim(v), '^v', ''), '.')) with ordinality as t(p, i))
  end
$$;

create function private.saves_version_guard()
returns trigger
language plpgsql set search_path = ''
as $$
declare
  old_v int[] := private.version_parts(old.app_version);
  new_v int[] := private.version_parts(new.app_version);
begin
  if coalesce(auth.role(), '') = 'authenticated'
     and old_v is not null and new_v is not null and old_v > new_v then
    raise exception 'save_version_older'
      using errcode = 'P0001', detail = old.app_version,
            hint = '더 새 버전 앱이 쓴 기록이에요. 앱을 업데이트해 주세요.';
  end if;
  return new;
end
$$;

create trigger saves_version_guard
  before update on public.saves
  for each row execute function private.saves_version_guard();
