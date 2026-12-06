-- 플레이 기록(game_log): "뽑았던 펫이 없어졌다", "산 것이 사라졌다", "보석이 어디로 갔나" 같은 문의를 서버 기록으로 확인할 수 있게,
-- 앱이 중요한 일(뽑기·구매·판매·우편·오락실 보석·기록이 통째로 바뀐 일)을 한 줄씩 서버에 남김 (이슈 #71, 주인 결정 2026-12-06)
-- 설계: docs/plans/2026-12-06-플레이-기록.md
--
-- 1. 표 game_log: 한 줄 = 일 하나. user_id, device_id, app_version, at(앱 시계, 서버 지금 ±1일로 맞춤), created_at(서버가 받은 때),
--    kind(아래 정해진 목록), data(jsonb 객체, 글자로 2048자 이하), cid(앱이 줄마다 만든 uuid).
--    (user_id, cid) 유일 색인으로, 같은 줄을 다시 보내도(오프라인 뒤 재시도, 응답을 잃음) 한 번만 저장됨.
--    kind: gacha 뽑기, buy 구매, sell 바구니 판매, exchange 중복 동물 교환, mail 운영 우편 받기, arcade 오락실 보석(판·주간 보상),
--          sync 서버 기록으로 바뀜, season 시즌 초기화, import 불러오기, reset 기록 초기화, revert 앱 밖에서 바뀐 저장 파일 되돌림, debug 디버그 조작.
--    data 는 kind 마다 앱이 정하는 모양이고 서버는 객체인지와 크기만 봄. 다만 gacha 는 {batch(1 또는 10), cost, results(길이 = batch,
--    칸 {"kind": animal/coin/gem, "id"(동물만), "n", "dup"(동물만, 선택)})} 모양을 서버도 확인함.
--    서버는 농장 기록을 보지 않으므로 이 표는 '앱이 말한 것'의 기록이다 (앱을 고치면 거짓 줄을 쓸 수 있음. 알고 있는 빈틈).
-- 2. log_events(p_rows) -> 이번에 새로 저장한 줄 수 (로그인한 사람, 내 것만). 한 번에 1~20줄, 사람당 24시간에 3000줄까지.
--    오류 이름: not_logged_in, game_log_invalid (모양이 틀림: 이 호출은 통째로 거절), game_log_limit (하루 상한: 통째로 되돌아감).
-- 3. admin_game_log(p_nickname, p_kinds, p_limit) -> {"nickname", "rows": [최근 줄 (기기 이름 포함)]} (관리자·주인).
--    p_kinds 가 비어 있거나 null 이면 모든 종류. 오류: not_admin, game_log_unknown_nickname. 읽기만 하므로 관리 기록(admin_log)에는 남기지 않음.
-- 표는 RLS 를 켜고 정책을 두지 않음: 사용자는 RPC 로만 씀. 사용자가 지워지면 줄도 함께 지워짐 (on delete cascade).

-- ---------------------------------------------------------------------------
-- 도우미
-- ---------------------------------------------------------------------------
-- 정해진 종류
create function private.game_log_kinds()
returns text[]
language sql immutable set search_path = ''
as $$
  select array['gacha', 'buy', 'sell', 'exchange', 'mail', 'arcade', 'sync', 'season', 'import', 'reset', 'revert', 'debug']
$$;

-- gacha 결과 한 칸 검사: {"kind", "id"(동물만), "n", "dup"(동물만, 선택)} 외의 칸이 없음. 위에서부터 차례로 보므로 앞 검사를 통과한 값만 형 변환함
create function private.gacha_result_ok(v jsonb)
returns boolean
language plpgsql immutable set search_path = ''
as $$
declare
  k text;
  n bigint;
begin
  if jsonb_typeof(v) <> 'object' then
    return false;
  end if;
  for k in select jsonb_object_keys(v) loop
    if k not in ('kind', 'id', 'n', 'dup') then
      return false;
    end if;
  end loop;
  if jsonb_typeof(v -> 'kind') is distinct from 'string' or (v ->> 'kind') not in ('animal', 'coin', 'gem') then
    return false;
  end if;
  if jsonb_typeof(v -> 'n') is distinct from 'number' or (v ->> 'n') !~ '^[0-9]{1,12}$' then
    return false;
  end if;
  n := (v ->> 'n')::bigint;
  if n < 1 then
    return false;
  end if;
  if (v ->> 'kind') = 'animal' then
    return coalesce(jsonb_typeof(v -> 'id') = 'string' and (v ->> 'id') ~ '^[a-z0-9_]{1,32}$' and n <= 100000
                    and (not v ? 'dup' or jsonb_typeof(v -> 'dup') = 'boolean'), false);
  end if;
  if v ? 'id' or v ? 'dup' then
    return false;
  end if;
  return (v ->> 'kind') = 'coin' or n <= 1000;                       -- gem
end
$$;

-- gacha 의 data 검사: {"batch": 1 또는 10, "cost": 0~1000000, "results": 길이 = batch 의 결과 배열} 외의 칸이 없음
create function private.gacha_data_ok(d jsonb)
returns boolean
language plpgsql immutable set search_path = ''
as $$
declare
  k text;
  e jsonb;
begin
  if jsonb_typeof(d) <> 'object' then
    return false;
  end if;
  for k in select jsonb_object_keys(d) loop
    if k not in ('batch', 'cost', 'results') then
      return false;
    end if;
  end loop;
  if jsonb_typeof(d -> 'batch') is distinct from 'number' or (d ->> 'batch') not in ('1', '10') then
    return false;
  end if;
  if jsonb_typeof(d -> 'cost') is distinct from 'number' or (d ->> 'cost') !~ '^[0-9]{1,7}$' or (d ->> 'cost')::int > 1000000 then
    return false;
  end if;
  if jsonb_typeof(d -> 'results') is distinct from 'array' or jsonb_array_length(d -> 'results') <> (d ->> 'batch')::int then
    return false;
  end if;
  for e in select x.value from jsonb_array_elements(d -> 'results') x loop
    if not private.gacha_result_ok(e) then
      return false;
    end if;
  end loop;
  return true;
end
$$;

-- data 검사 (표 제약과 보내는 줄 검사가 같이 씀): 객체이고, 글자로 2048자 이하이고, gacha 면 모양이 맞음
create function private.game_log_data_ok(p_kind text, d jsonb)
returns boolean
language plpgsql immutable set search_path = ''
as $$
begin
  if d is null or jsonb_typeof(d) <> 'object' or char_length(d::text) > 2048 then
    return false;
  end if;
  if p_kind = 'gacha' then
    return private.gacha_data_ok(d);
  end if;
  return true;
end
$$;

-- 보내는 줄 한 칸 검사: {"cid", "device_id", "app_version", "at", "kind", "data"} 외의 칸이 없음 (at 은 글자만 봄)
create function private.game_log_row_ok(r jsonb)
returns boolean
language plpgsql immutable set search_path = ''
as $$
declare
  k text;
begin
  if jsonb_typeof(r) <> 'object' then
    return false;
  end if;
  for k in select jsonb_object_keys(r) loop
    if k not in ('cid', 'device_id', 'app_version', 'at', 'kind', 'data') then
      return false;
    end if;
  end loop;
  if jsonb_typeof(r -> 'cid') is distinct from 'string'
     or (r ->> 'cid') !~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' then
    return false;
  end if;
  if coalesce(jsonb_typeof(r -> 'device_id'), 'null') not in ('string', 'null')
     or coalesce(jsonb_typeof(r -> 'app_version'), 'null') not in ('string', 'null')
     or coalesce(char_length(r ->> 'device_id'), 0) > 100 or coalesce(char_length(r ->> 'app_version'), 0) > 32 then
    return false;
  end if;
  if jsonb_typeof(r -> 'at') is distinct from 'string' then
    return false;
  end if;
  if jsonb_typeof(r -> 'kind') is distinct from 'string' or not ((r ->> 'kind') = any (private.game_log_kinds())) then
    return false;
  end if;
  return private.game_log_data_ok(r ->> 'kind', r -> 'data');
end
$$;

-- ---------------------------------------------------------------------------
-- 표
-- ---------------------------------------------------------------------------
create table public.game_log (
  id          bigint generated always as identity primary key,
  user_id     uuid not null references auth.users (id) on delete cascade,
  cid         uuid not null,                          -- 앱이 줄마다 만든 번호 (다시 보내도 한 번만 저장)
  device_id   text,
  app_version text,
  at          timestamptz not null,                   -- 앱 시계 (서버 지금 ±1일로 맞춤)
  created_at  timestamptz not null default now(),     -- 서버가 받은 때
  kind        text not null check (kind = any (private.game_log_kinds())),
  data        jsonb not null,
  unique (user_id, cid),
  constraint game_log_text_length check (coalesce(char_length(device_id), 0) <= 100 and coalesce(char_length(app_version), 0) <= 32),
  constraint game_log_data check (private.game_log_data_ok(kind, data))
);
create index game_log_user_idx on public.game_log (user_id, created_at desc, id desc);
alter table public.game_log enable row level security;
revoke all on public.game_log from anon, authenticated;
grant select, insert, update, delete on public.game_log to service_role;

-- ---------------------------------------------------------------------------
-- 앱이 보내기 (로그인한 사람)
-- ---------------------------------------------------------------------------
-- p_rows: [{"cid", "device_id", "app_version", "at", "kind", "data"}] 1~20줄 -> 이번에 새로 저장한 줄 수.
-- 모양이 하나라도 틀리면 아무것도 저장하지 않고 'game_log_invalid'. 같은 cid 는 건너뜀 (센 수에서도 뺌).
create function public.log_events(p_rows jsonb)
returns int
language plpgsql security definer set search_path = ''
as $$
declare
  me     uuid := auth.uid();
  r      jsonb;
  v_at   timestamptz;
  v_n    int := 0;
  v_got  int;
  v_used int;
  v_cap  constant int := 3000;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if p_rows is null or jsonb_typeof(p_rows) <> 'array' or jsonb_array_length(p_rows) not between 1 and 20 then
    raise exception 'game_log_invalid' using errcode = 'P0001';
  end if;
  select count(*) into v_used from public.game_log g where g.user_id = me and g.created_at > now() - interval '24 hours';
  for r in select e.value from jsonb_array_elements(p_rows) e loop
    if not private.game_log_row_ok(r) then
      raise exception 'game_log_invalid' using errcode = 'P0001';
    end if;
    begin
      v_at := (r ->> 'at')::timestamptz;
    exception when others then
      raise exception 'game_log_invalid' using errcode = 'P0001';
    end;
    v_at := least(greatest(v_at, now() - interval '1 day'), now() + interval '1 day');
    insert into public.game_log (user_id, cid, device_id, app_version, at, kind, data)
      values (me, (r ->> 'cid')::uuid, nullif(r ->> 'device_id', ''), nullif(r ->> 'app_version', ''), v_at,
              r ->> 'kind', r -> 'data')
      on conflict (user_id, cid) do nothing;
    get diagnostics v_got = row_count;
    v_n := v_n + v_got;
  end loop;
  if v_used + v_n > v_cap then
    raise exception 'game_log_limit' using errcode = 'P0001';      -- 통째로 되돌아감 (이번 호출은 저장하지 않음)
  end if;
  return v_n;
end
$$;

-- ---------------------------------------------------------------------------
-- 관리 (관리자·주인)
-- ---------------------------------------------------------------------------
-- 닉네임(대소문자 무시)의 최근 기록 -> {"nickname", "rows": [{id, at, created_at, device_id, device_name, app_version, kind, data}]}
-- (최근 것이 위, p_kinds 가 비어 있거나 null 이면 모든 종류, p_limit 은 1~200, 비우면 100)
create function public.admin_game_log(p_nickname text, p_kinds text[] default null, p_limit int default 100)
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
declare
  v_uid  uuid;
  v_nick text;
  v_lim  int := least(greatest(coalesce(p_limit, 100), 1), 200);
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  select p.user_id, p.nickname into v_uid, v_nick from public.profiles p
   where lower(p.nickname) = lower(btrim(coalesce(p_nickname, ''), E' \t\r\n　'));
  if v_uid is null then
    raise exception 'game_log_unknown_nickname' using errcode = 'P0001';
  end if;
  return jsonb_build_object(
    'nickname', v_nick,
    'rows', coalesce((select jsonb_agg(jsonb_build_object('id', g.id, 'at', g.at, 'created_at', g.created_at,
                                                          'device_id', g.device_id, 'device_name', d.device_name,
                                                          'app_version', g.app_version, 'kind', g.kind, 'data', g.data)
                                       order by g.created_at desc, g.id desc)
                        from (select * from public.game_log x
                               where x.user_id = v_uid and (coalesce(cardinality(p_kinds), 0) = 0 or x.kind = any (p_kinds))
                               order by x.created_at desc, x.id desc limit v_lim) g
                        left join public.devices d on d.user_id = g.user_id and d.device_id = g.device_id), '[]'::jsonb));
end
$$;

-- ---------------------------------------------------------------------------
-- 실행 권한
-- ---------------------------------------------------------------------------
revoke all on function private.game_log_kinds(), private.gacha_result_ok(jsonb), private.gacha_data_ok(jsonb),
  private.game_log_data_ok(text, jsonb), private.game_log_row_ok(jsonb) from public, anon, authenticated;
revoke all on function public.log_events(jsonb), public.admin_game_log(text, text[], int) from public, anon, authenticated;
grant execute on function public.log_events(jsonb), public.admin_game_log(text, text[], int) to authenticated;
