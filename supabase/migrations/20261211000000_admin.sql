-- 관리자 기능: 관리자 권한, 배율, 시즌, 매크로 의심 풀기. 설계: docs/plans/2026-12-04-관리자-기능.md
--
-- 1. 권한 'admin' (주인 > 관리자 > 펫 담당 > 일반). 관리자는 펫 관리도 함. 권한을 주는 것은 지금처럼 주인만 (set_role).
-- 2. 배율: app_config 'rates' = {"exp":1,"grow":1,"coin":1,"gem":1} (JSON 글자). 누구나 game_rates() 로 읽음(로그인 안 해도).
--    관리자는 admin_set_rates 로 바꿈. 경험치 배율을 올리면 레벨 한도(exp_cap_mult)를 (지금까지 가장 큰 경험치 배율 * 5)로 올림
--    (20261210000000_tamper_guard.sql 의 레벨 검사가 배율 때문에 오른 레벨을 잡지 않게). 한도는 내리지 않음.
-- 3. 시즌: seasons 표, saves.season. admin_start_season 이 한 번에 (지난 기록 보관 → 새 시즌 → 순위 요약 0으로 → 최소 버전 올림).
--    농장 초기화(성장만)는 앱이 합니다 (core 의 규칙 한 곳): 앱은 올릴 때 시즌 번호를 같이 보내고, 지난 시즌 번호로 온 저장은
--    'season_changed' 로 거절 → 앱이 초기화한 뒤 새 시즌으로 다시 올림. 시즌을 모르는 예전 앱은 최소 버전으로 막음.
--    같이 치기 우편함(press_inbox)과 반영 위치(absorbed)는 그대로 둡니다 (누적끼리의 차이만 쓰므로 시즌과 상관없이 맞음).
-- 4. 매크로 의심 풀기: admin_flagged() 목록, admin_clear_flag(user) 로 풀기 (하루 칸도 다시 잡음).
-- 모든 관리 동작은 admin_log 에 남습니다 (누가, 언제, 무엇을).

-- ---------------------------------------------------------------------------
-- 1. 권한
-- ---------------------------------------------------------------------------
alter table public.profiles drop constraint profiles_role_check;
alter table public.profiles add constraint profiles_role_check check (role in ('user', 'pet_admin', 'admin', 'owner'));

create or replace function private.is_pet_admin()
returns boolean
language sql stable security definer set search_path = ''
as $$
  select coalesce(private.role_of(auth.uid()) in ('pet_admin', 'admin', 'owner'), false)
$$;

create function private.is_admin()
returns boolean
language sql stable security definer set search_path = ''
as $$
  select coalesce(private.role_of(auth.uid()) in ('admin', 'owner'), false)
$$;

create or replace function private.role_rank(r text)
returns int
language sql immutable set search_path = ''
as $$
  select case r when 'owner' then 4 when 'admin' then 3 when 'pet_admin' then 2 when 'user' then 1 else 0 end
$$;

create or replace function public.set_role(target uuid, new_role text)
returns public.profiles
language plpgsql security definer set search_path = ''
as $$
declare
  me       uuid := auth.uid();
  old_role text;
  res      public.profiles;
begin
  if private.role_of(me) is distinct from 'owner' then
    raise exception 'not_owner' using errcode = 'P0001';
  end if;
  if new_role is null or new_role not in ('user', 'pet_admin', 'admin', 'owner') then
    raise exception 'role_invalid' using errcode = 'P0001';
  end if;
  perform 1 from public.profiles p where p.role = 'owner' for update;
  select p.role into old_role from public.profiles p where p.user_id = target for update;
  if not found then
    raise exception 'not_found' using errcode = 'P0001';
  end if;
  if old_role = 'owner' and new_role <> 'owner'
     and (select count(*) from public.profiles p where p.role = 'owner') <= 1 then
    raise exception 'last_owner' using errcode = 'P0001';
  end if;
  update public.profiles p set role = new_role where p.user_id = target returning * into res;
  return res;
end
$$;

-- ---------------------------------------------------------------------------
-- 관리 기록
-- ---------------------------------------------------------------------------
create table public.admin_log (
  id      bigint generated always as identity primary key,
  at      timestamptz not null default now(),
  by_user uuid,
  action  text not null,
  detail  jsonb not null default '{}'::jsonb
);
alter table public.admin_log enable row level security;
revoke all on public.admin_log from anon, authenticated;
grant select, insert on public.admin_log to service_role;

create function private.admin_note(p_action text, p_detail jsonb)
returns void
language sql security definer set search_path = ''
as $$
  insert into public.admin_log (by_user, action, detail) values (auth.uid(), p_action, coalesce(p_detail, '{}'::jsonb))
$$;

-- ---------------------------------------------------------------------------
-- 2. 배율
-- ---------------------------------------------------------------------------
insert into public.app_config (key, value) values ('rates', '{"exp": 1, "grow": 1, "coin": 1, "gem": 1}')
  on conflict (key) do nothing;

-- 지금 배율 (누구나, 로그인 안 해도). 이상한 값은 1로.
create function public.game_rates()
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
declare
  raw jsonb;
  out jsonb := '{}'::jsonb;
  k   text;
  v   numeric;
begin
  begin
    select c.value::jsonb into raw from public.app_config c where c.key = 'rates';
  exception when others then
    raw := null;
  end;
  foreach k in array array['exp', 'grow', 'coin', 'gem'] loop
    v := case when jsonb_typeof(raw -> k) = 'number' then (raw ->> k)::numeric end;
    if v is null or v < 0.1 or v > 10 then
      v := 1;
    end if;
    out := out || jsonb_build_object(k, v);
  end loop;
  return out;
end
$$;

-- 배율 바꾸기 (관리자). p_rates 에 있는 항목만 바꿈. 0.1 ~ 10.
create function public.admin_set_rates(p_rates jsonb)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  cur  jsonb;
  k    text;
  v    numeric;
  capm numeric;
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  if p_rates is null or jsonb_typeof(p_rates) <> 'object' then
    raise exception 'rates_invalid' using errcode = 'P0001';
  end if;
  cur := public.game_rates();
  for k in select jsonb_object_keys(p_rates) loop
    if k not in ('exp', 'grow', 'coin', 'gem') or jsonb_typeof(p_rates -> k) <> 'number' then
      raise exception 'rates_invalid' using errcode = 'P0001';
    end if;
    v := trim_scale(round((p_rates ->> k)::numeric, 2));
    if v < 0.1 or v > 10 then
      raise exception 'rates_invalid' using errcode = 'P0001';
    end if;
    cur := cur || jsonb_build_object(k, v);
  end loop;
  insert into public.app_config (key, value, updated_at) values ('rates', cur::text, now())
    on conflict (key) do update set value = excluded.value, updated_at = excluded.updated_at;
  -- 레벨 한도: 지금까지 가장 큰 경험치 배율 * 5 (레벨 부스터 최대 배수). 내리지 않음.
  select case when c.value ~ '^[0-9]+(\.[0-9]+)?$' then c.value::numeric end into capm
    from public.app_config c where c.key = 'exp_cap_mult';
  if coalesce(capm, 5) < 5 * greatest((cur ->> 'exp')::numeric, 1) then
    insert into public.app_config (key, value, updated_at)
      values ('exp_cap_mult', trim_scale(5 * greatest((cur ->> 'exp')::numeric, 1))::text, now())
      on conflict (key) do update set value = excluded.value, updated_at = excluded.updated_at;
  end if;
  perform private.admin_note('set_rates', cur);
  return cur;
end
$$;

-- ---------------------------------------------------------------------------
-- 3. 시즌
-- ---------------------------------------------------------------------------
create table public.seasons (
  id         int primary key,
  name       text not null check (char_length(name) between 1 and 40),
  started_at timestamptz not null default now(),
  started_by uuid
);
alter table public.seasons enable row level security;
revoke all on public.seasons from anon, authenticated;
grant select, insert, update, delete on public.seasons to service_role;
insert into public.seasons (id, name, started_at) values (1, '시즌 1', '2026-11-01 00:00:00+09');

alter table public.saves add column season int not null default 1;

create table public.season_archive (
  season       int not null,
  user_id      uuid not null,
  nickname     text,
  total        bigint,
  level        int,
  animal_count int,
  flagged      boolean,
  rank         bigint,
  farm         jsonb,
  saved_at     timestamptz not null default now(),
  primary key (season, user_id)
);
alter table public.season_archive enable row level security;
revoke all on public.season_archive from anon, authenticated;
grant select, insert on public.season_archive to service_role;

create function private.season_now()
returns int
language sql stable security definer set search_path = ''
as $$
  select coalesce(max(s.id), 1) from public.seasons s
$$;

-- 지금 시즌 (누구나)
create function public.current_season()
returns table (id int, name text, started_at timestamptz)
language sql stable security definer set search_path = ''
as $$
  select s.id, s.name, s.started_at from public.seasons s order by s.id desc limit 1
$$;

-- 저장 막기: 로그인한 사용자가 지난 시즌 번호로 올리면 'season_changed' (detail = 지금 시즌 번호)
create function private.saves_season_guard()
returns trigger
language plpgsql security definer set search_path = ''
as $$
declare
  cur int;
begin
  if coalesce(auth.role(), '') <> 'authenticated' then
    return new;
  end if;
  if tg_op = 'UPDATE' and new.farm is not distinct from old.farm and new.total is not distinct from old.total
     and new.season is not distinct from old.season then
    return new;
  end if;
  cur := private.season_now();
  if new.season is null or new.season < cur then
    raise exception 'season_changed' using errcode = 'P0001', detail = cur::text,
          hint = '새 시즌이 시작됐어요. 앱이 농장을 새 시즌으로 바꾼 뒤 다시 올립니다.';
  end if;
  if new.season > cur then
    raise exception 'season_invalid' using errcode = 'P0001', detail = cur::text;
  end if;
  return new;
end
$$;

create trigger saves_season_guard
  before insert or update on public.saves
  for each row execute function private.saves_season_guard();

-- 새 시즌 시작 (관리자). p_confirm 이 p_name 과 같아야 함. p_min_version: 시즌을 아는 앱의 최소 버전 (지금보다 낮추지 않음).
create function public.admin_start_season(p_name text, p_confirm text, p_min_version text)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  old_id int;
  new_id int;
  nm     text := btrim(coalesce(p_name, ''));
  cur_v  text;
  n      int;
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  if char_length(nm) < 1 or char_length(nm) > 40 then
    raise exception 'season_name_invalid' using errcode = 'P0001';
  end if;
  if btrim(coalesce(p_confirm, '')) <> nm then
    raise exception 'season_confirm_mismatch' using errcode = 'P0001';
  end if;
  if private.version_parts(p_min_version) is null then
    raise exception 'version_invalid' using errcode = 'P0001';
  end if;
  lock table public.seasons in exclusive mode;
  old_id := private.season_now();
  new_id := old_id + 1;

  -- 지난 시즌 보관 (전체 순위 자리 포함)
  insert into public.season_archive (season, user_id, nickname, total, level, animal_count, flagged, rank, farm)
  select old_id, s.user_id, st.nickname, s.total, s.level, st.animal_count, st.flagged,
         rank() over (order by coalesce(st.flagged, false), s.level desc, s.total desc),
         s.farm
    from public.saves s left join public.stats st using (user_id);
  get diagnostics n = row_count;

  insert into public.seasons (id, name, started_by) values (new_id, nm, auth.uid());

  -- 순위 요약을 새로 시작 (의심 표시는 남김. 하루 칸 기준도 0부터)
  update public.stats s
     set total = 0, level = 1, updated_at = now(),
         day_start = (now() at time zone 'Asia/Seoul')::date, day_base = 0, day_allow = 500000;

  -- 최소 버전: 시즌을 모르는 앱이 지난 시즌 농장을 다시 올리지 못하게 (낮추지는 않음)
  select c.value into cur_v from public.app_config c where c.key = 'min_app_version';
  if cur_v is null or private.version_parts(cur_v) is null
     or private.version_parts(p_min_version) > private.version_parts(cur_v) then
    insert into public.app_config (key, value, updated_at) values ('min_app_version', btrim(p_min_version), now())
      on conflict (key) do update set value = excluded.value, updated_at = excluded.updated_at;
  end if;

  perform private.admin_note('start_season', jsonb_build_object('season', new_id, 'name', nm, 'archived', n,
                                                                'min_version', p_min_version));
  return jsonb_build_object('season', new_id, 'name', nm, 'archived', n);
end
$$;

-- 하루 칸: 새 시즌으로 처음 올린 기록은 total 이 지난 시즌보다 작아도 그 total 전부가 새 시즌에 친 수
create or replace function private.saves_to_daily()
returns trigger
language plpgsql security definer set search_path = ''
as $$
declare
  delta bigint;
begin
  if coalesce(current_setting('ssalmeok.skip_daily', true), '') = 'on' then   -- 계정 합치기 중
    return null;
  end if;
  delta := case when new.season > old.season then new.total else new.total - old.total end;
  if delta <= 0 then
    return null;
  end if;
  insert into public.stats_daily as d (user_id, day, presses)
  values (new.user_id, private.kst_today(), delta)
  on conflict (user_id, day) do update set presses = d.presses + excluded.presses;
  return null;
end
$$;

drop trigger saves_to_daily on public.saves;
create trigger saves_to_daily
  after update of total, season on public.saves
  for each row when (new.total > old.total or new.season > old.season)
  execute function private.saves_to_daily();

-- 기간에 'season' (지금 시즌 시작일부터, back 은 0만) 더하기
create or replace function private.period_range(period text, back int)
returns table (d_from date, d_to date)
language plpgsql stable set search_path = ''
as $$
declare
  today date := private.kst_today();
  b     int := coalesce(back, 0);
  s     date;
  e     date;
begin
  if b < 0 or b > 366 then
    raise exception 'period_invalid' using errcode = 'P0001';
  end if;
  if period = 'day' then
    s := today - b;
    return query select s, s + 1;
  elsif period = 'week' then
    s := date_trunc('week', today::timestamp)::date - 7 * b;
    return query select s, s + 7;
  elsif period = 'month' then
    s := (date_trunc('month', today::timestamp) - make_interval(months => b))::date;
    return query select s, (s + interval '1 month')::date;
  elsif period = 'season' then
    select (x.started_at at time zone 'Asia/Seoul')::date into s
      from public.seasons x where x.id = private.season_now() - b;
    if s is null then
      raise exception 'period_invalid' using errcode = 'P0001';
    end if;
    select (x.started_at at time zone 'Asia/Seoul')::date into e
      from public.seasons x where x.id = private.season_now() - b + 1;
    return query select s, coalesce(e, today + 1);
  else
    raise exception 'period_invalid' using errcode = 'P0001';
  end if;
end
$$;

-- ---------------------------------------------------------------------------
-- 4. 매크로 의심 목록과 풀기
-- ---------------------------------------------------------------------------
create function public.admin_flagged()
returns table (user_id uuid, nickname text, level int, total bigint, flag_reason text, updated_at timestamptz)
language plpgsql stable security definer set search_path = ''
as $$
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  return query
    select s.user_id, p.nickname, s.level, s.total, s.flag_reason, s.updated_at
      from public.stats s join public.profiles p using (user_id)
     where s.flagged
     order by s.updated_at desc;
end
$$;

create function public.admin_clear_flag(target uuid)
returns void
language plpgsql security definer set search_path = ''
as $$
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  update public.stats s
     set flagged = false, flag_reason = null,
         day_start = (now() at time zone 'Asia/Seoul')::date, day_base = s.total, day_allow = 500000
   where s.user_id = target;
  if not found then
    raise exception 'not_found' using errcode = 'P0001';
  end if;
  perform private.admin_note('clear_flag', jsonb_build_object('user_id', target));
end
$$;

-- ---------------------------------------------------------------------------
-- 실행 권한
-- ---------------------------------------------------------------------------
revoke all on function private.is_admin(), private.admin_note(text, jsonb), private.season_now(),
  private.saves_season_guard()
  from public, anon, authenticated;
grant execute on function private.is_admin() to authenticated;

revoke all on function public.game_rates(), public.current_season(), public.admin_set_rates(jsonb),
  public.admin_start_season(text, text, text), public.admin_flagged(), public.admin_clear_flag(uuid)
  from public, anon, authenticated;
grant execute on function public.game_rates(), public.current_season() to anon, authenticated;
grant execute on function public.admin_set_rates(jsonb), public.admin_start_season(text, text, text),
  public.admin_flagged(), public.admin_clear_flag(uuid) to authenticated;
