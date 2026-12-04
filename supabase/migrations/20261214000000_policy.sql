-- 정책 예약 적용: 정책 변경 번호(1분 확인), 배율·뽑기 예약, 콘텐츠 예약, 받아 간 사람 수, 펫 담당 권한 없애기.
-- 설계: docs/plans/2026-12-04-정책-예약-적용.md (주인 결정 2026-12-04)
--
-- A. 정책 변경 번호: policy_head_state 한 줄. 앱이 다시 받아야 할 것(배율 예약, 콘텐츠, 펫, 시즌, app_config)이 바뀌면
--    트리거가 version 을 1 올림. 앱은 1분마다 policy_head() 만 부르고, 번호가 바뀌었을 때만 나머지를 받음.
--    줄 단위(for each row) 트리거라서 RLS 로 막혀 0줄이 바뀐 쓰기는 번호를 올리지 않음 (아무나 번호를 올려 모든 앱이 다시 받게 하지 못함).
-- B. 예약 적용: 모든 앱이 받은 때와 상관없이 같은 서버 시각에 바뀌게.
--    - 배율: rate_schedule (rates, effective_at). 지금 배율 = effective_at <= 지금 인 줄 중 가장 늦은 것.
--      admin_set_rates(p_rates, p_at) 는 바로 쓰지 않고 예약을 넣음 (기본: 2분 뒤, 분 단위로 올림. 90초~30일).
--      배율에 뽑기 3가지(gacha_animal 절댓값, gacha_coin·gacha_cost 배수)를 더함.
--    - 콘텐츠: content.effective_at, content.prev. 앱은 지금 < effective_at 이면 prev(null = 아직 없음), 아니면 지금 칸을 씀.
--    - 펫: 예약 없음(지금처럼 바로). 번호만 올림.
-- C. 받아 간 사람 수: policy_seen (로그인한 앱이 적용한 번호와 5분마다 켜 있음), admin_policy_status() (관리자).
-- D. 'pet_admin' 권한 없앰: 콘텐츠·펫 관리는 관리자·주인만. 있던 pet_admin 은 user 로.

-- ---------------------------------------------------------------------------
-- D. 펫 담당 권한 없애기
-- ---------------------------------------------------------------------------
update public.profiles set role = 'user' where role = 'pet_admin';
alter table public.profiles drop constraint profiles_role_check;
alter table public.profiles add constraint profiles_role_check check (role in ('user', 'admin', 'owner'));

-- 예전 정책(pets 표, pets 버킷)이 이 이름을 부르므로 함수는 남기고 관리자·주인만 참으로
create or replace function private.is_pet_admin()
returns boolean
language sql stable security definer set search_path = ''
as $$
  select private.is_admin()
$$;

create or replace function private.role_rank(r text)
returns int
language sql immutable set search_path = ''
as $$
  select case r when 'owner' then 3 when 'admin' then 2 when 'user' then 1 else 0 end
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
  if new_role is null or new_role not in ('user', 'admin', 'owner') then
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
-- A. 정책 변경 번호
-- ---------------------------------------------------------------------------
create table public.policy_head_state (
  id         int primary key default 1 check (id = 1),
  version    bigint not null default 1,
  changed_at timestamptz not null default now()
);
alter table public.policy_head_state enable row level security;
revoke all on public.policy_head_state from anon, authenticated;
grant select on public.policy_head_state to service_role;
insert into public.policy_head_state (id, version) values (1, 1);

create function private.policy_bump()
returns trigger
language plpgsql security definer set search_path = ''
as $$
begin
  update public.policy_head_state s set version = s.version + 1, changed_at = now() where s.id = 1;
  return null;
end
$$;

-- 지금 정책 번호와 서버 시각 (누구나, 로그인 안 해도). 앱은 1분마다 이것만 부름.
create function public.policy_head()
returns jsonb
language sql stable security definer set search_path = ''
as $$
  select jsonb_build_object('version', coalesce((select s.version from public.policy_head_state s where s.id = 1), 0),
                            'now', now())
$$;

-- ---------------------------------------------------------------------------
-- 예약 시각 규칙 (배율과 콘텐츠가 같이 씀)
-- ---------------------------------------------------------------------------
-- 로그인한 사용자(p_user): null 이면 2분 뒤를 분 단위로 올린 때. 90초 안쪽은 'policy_too_soon', 30일 넘으면 'policy_too_late'.
-- 서버 안의 일(SQL Editor, service_role): 아무 때나 됨. null 이면 지금.
create function private.policy_at(p_at timestamptz, p_user boolean)
returns timestamptz
language plpgsql stable set search_path = ''
as $$
declare
  t timestamptz := now() + interval '2 minutes';
begin
  if not p_user then
    return coalesce(p_at, now());
  end if;
  if p_at is null then
    return date_trunc('minute', t) + case when date_trunc('minute', t) < t then interval '1 minute' else interval '0' end;
  end if;
  if p_at < now() + interval '90 seconds' then
    raise exception 'policy_too_soon' using errcode = 'P0001',
          hint = '예약 시각은 지금부터 90초 뒤보다 늦어야 해요.';
  end if;
  if p_at > now() + interval '30 days' then
    raise exception 'policy_too_late' using errcode = 'P0001',
          hint = '예약 시각은 30일 안이어야 해요.';
  end if;
  return p_at;
end
$$;

-- ---------------------------------------------------------------------------
-- B-1, B-2. 배율 예약과 뽑기 값
-- ---------------------------------------------------------------------------
-- 배율 항목: 이름, 가장 작은 값, 가장 큰 값, 기본값. gacha_animal 은 배수가 아니라 확률 그대로(core/balance/gacha.py ANIMAL_CHANCE).
create function private.rate_spec()
returns table (k text, lo numeric, hi numeric, dflt numeric)
language sql immutable set search_path = ''
as $$
  values ('exp', 0.1, 10, 1), ('grow', 0.1, 10, 1), ('coin', 0.1, 10, 1), ('gem', 0.1, 10, 1),
         ('gacha_animal', 0.01, 1, 0.2), ('gacha_coin', 0.1, 10, 1), ('gacha_cost', 0.1, 10, 1)
$$;

-- 모든 항목이 있는 배율. 없거나 숫자가 아니거나 범위 밖인 항목은 기본값.
create function private.clean_rates(raw jsonb)
returns jsonb
language sql immutable set search_path = ''
as $$
  select coalesce(jsonb_object_agg(s.k,
           case when jsonb_typeof(raw -> s.k) = 'number' and (raw ->> s.k)::numeric between s.lo and s.hi
                then (raw ->> s.k)::numeric else s.dflt end), '{}'::jsonb)
    from private.rate_spec() s
$$;

create table public.rate_schedule (
  id           bigint generated always as identity primary key,
  rates        jsonb not null check (jsonb_typeof(rates) = 'object'),
  effective_at timestamptz not null,
  created_by   uuid references auth.users (id) on delete set null,
  created_at   timestamptz not null default now()
);
create index rate_schedule_effective_idx on public.rate_schedule (effective_at desc, id desc);
alter table public.rate_schedule enable row level security;
revoke all on public.rate_schedule from anon, authenticated;
grant select, insert, update, delete on public.rate_schedule to service_role;

-- 지금까지 쓰던 배율(app_config 'rates')을 첫 줄로 (적용 시각은 그 값을 쓴 때)
insert into public.rate_schedule (rates, effective_at)
select private.clean_rates(case when c.value ~ '^\s*\{' then c.value::jsonb end), c.updated_at
  from public.app_config c where c.key = 'rates';

-- 시각 t 에 적용 중인 배율. 예약이 하나도 없으면 app_config 'rates', 그것도 없으면 기본값.
create function private.rates_at(t timestamptz)
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
declare
  raw jsonb;
begin
  select r.rates into raw from public.rate_schedule r
   where r.effective_at <= t order by r.effective_at desc, r.id desc limit 1;
  if raw is null then
    begin
      select c.value::jsonb into raw from public.app_config c where c.key = 'rates';
    exception when others then
      raw := null;
    end;
  end if;
  return private.clean_rates(raw);
end
$$;

-- 지금 배율 (누구나). 예전 앱이 부르는 입구: 예전 네 칸(exp, grow, coin, gem)에 뽑기 세 칸이 더 붙음 (예전 앱은 모르는 칸을 버림).
create or replace function public.game_rates()
returns jsonb
language sql stable security definer set search_path = ''
as $$
  select private.rates_at(now())
$$;

-- 새 앱의 입구 (누구나): 서버 시각, 정책 번호, 지금 배율, 다음 예약(가장 이른 것, 없으면 null)
create function public.game_policy()
returns jsonb
language sql stable security definer set search_path = ''
as $$
  select jsonb_build_object(
    'now', now(),
    'version', coalesce((select s.version from public.policy_head_state s where s.id = 1), 0),
    'rates', private.rates_at(now()),
    'next', (select jsonb_build_object('rates', private.clean_rates(r.rates), 'at', r.effective_at)
               from public.rate_schedule r where r.effective_at > now()
              order by r.effective_at, r.id limit 1))
$$;

-- 배율 예약 (관리자). 예전 한 인자 입구(admin_set_rates(p_rates))를 없애고 p_at 에 기본값을 둔 하나로 합침:
-- PostgREST 는 같은 이름의 함수가 둘이면 {"p_rates": ...} 만 보낸 부름을 고르지 못하므로 (PGRST203) 하나만 둡니다.
-- - p_rates 에 없는 항목은 "가장 늦은 예약"(아직 안 온 예약이 있으면 그것, 없으면 지금 배율)의 값을 이어 받음.
-- - 아직 안 온 예약은 모두 지우고 이것으로 바꿈 (예약은 늘 많아야 하나).
-- - 레벨 한도(exp_cap_mult)는 바로 올림 (내리지 않음).
-- - 돌려주는 것: {"rates": {...}, "at": 적용 시각} + 예전 관리 창이 읽는 배율 칸(exp 등)을 맨 위에도.
drop function public.admin_set_rates(jsonb);
create function public.admin_set_rates(p_rates jsonb, p_at timestamptz default null)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  base jsonb;
  cur  jsonb;
  rk   text;
  v    numeric;
  s    record;
  at   timestamptz;
  capm numeric;
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  if p_rates is null or jsonb_typeof(p_rates) <> 'object' then
    raise exception 'rates_invalid' using errcode = 'P0001';
  end if;
  at := private.policy_at(p_at, true);
  lock table public.rate_schedule in exclusive mode;     -- 두 관리자가 동시에 바꿀 때 하나씩
  select r.rates into base from public.rate_schedule r order by r.effective_at desc, r.id desc limit 1;
  if base is null then
    base := private.rates_at(now());
  end if;
  cur := private.clean_rates(base);
  for rk in select jsonb_object_keys(p_rates) loop
    select * into s from private.rate_spec() x where x.k = rk;
    if not found or jsonb_typeof(p_rates -> rk) <> 'number' then
      raise exception 'rates_invalid' using errcode = 'P0001';
    end if;
    v := trim_scale(round((p_rates ->> rk)::numeric, 2));
    if v < s.lo or v > s.hi then
      raise exception 'rates_invalid' using errcode = 'P0001';
    end if;
    cur := cur || jsonb_build_object(rk, v);
  end loop;
  delete from public.rate_schedule r where r.effective_at > now();
  insert into public.rate_schedule (rates, effective_at, created_by) values (cur, at, auth.uid());
  -- 레벨 한도: 지금까지 가장 큰 경험치 배율 * 5 (레벨 부스터 최대 배수). 내리지 않음. 예약이어도 바로 올림.
  select case when c.value ~ '^[0-9]+(\.[0-9]+)?$' then c.value::numeric end into capm
    from public.app_config c where c.key = 'exp_cap_mult';
  if coalesce(capm, 5) < 5 * greatest((cur ->> 'exp')::numeric, 1) then
    insert into public.app_config (key, value, updated_at)
      values ('exp_cap_mult', trim_scale(5 * greatest((cur ->> 'exp')::numeric, 1))::text, now())
      on conflict (key) do update set value = excluded.value, updated_at = excluded.updated_at;
  end if;
  perform private.admin_note('set_rates', jsonb_build_object('rates', cur, 'at', at));
  return cur || jsonb_build_object('rates', cur, 'at', at);
end
$$;

-- ---------------------------------------------------------------------------
-- B-3. 콘텐츠 예약
-- ---------------------------------------------------------------------------
-- 있던 줄은 이미 적용된 것: 적용 시각 = 마지막으로 바뀐 때. (예전 트리거는 보이는 칸이 그대로면 rev·updated_at 을 그대로 둠)
alter table public.content add column effective_at timestamptz;
alter table public.content add column prev jsonb;
update public.content set effective_at = updated_at;
alter table public.content alter column effective_at set not null;
alter table public.content add constraint content_prev_size check (pg_column_size(prev) <= 98304);

-- 보이는 칸(data, files, status, sort)이 바뀌면 예약:
-- - effective_at: 보내지 않았거나 null 이면 2분 뒤(분 단위로 올림). 90초~30일 (private.policy_at).
--   고치는 줄의 effective_at 을 그대로 보낸 것은 "보내지 않음"과 같음. 다만 아직 90초 넘게 남은 예약이면 그 시각을 그대로 씀.
-- - prev: 지금 적용 중인 모습. 고치기 전 줄이 이미 적용됐으면(old.effective_at <= 지금) 그 줄의 {data, files, status, sort},
--   아직 예약 중이면 old.prev 그대로 (예약 중에 두 번 고쳐도 진짜 적용 중인 모습이 남음).
-- - 새로 만든 줄: prev = null (effective_at 에 나타남).
-- 보이는 칸이 그대로이고 아직 오지 않은 예약의 effective_at 만 바꾸면 시각만 다시 예약 (rev 가 오름). 이미 적용된 줄의 시각만 바꾸는 것은 무시.
create or replace function private.content_before_write()
returns trigger
language plpgsql set search_path = ''
as $$
declare
  e       record;
  is_user boolean := coalesce(auth.role(), '') = 'authenticated';
  at      timestamptz;
begin
  if tg_op = 'UPDATE' and (new.kind, new.id) is distinct from (old.kind, old.id) then
    raise exception 'content_id_immutable' using errcode = 'P0001';
  end if;
  if jsonb_typeof(new.data) <> 'object' or jsonb_typeof(new.files) <> 'object' then
    raise exception 'content_invalid' using errcode = 'P0001';
  end if;
  for e in select * from jsonb_each(new.files) loop
    if not (e.key = any (private.content_slots(new.kind)))
       or jsonb_typeof(e.value) <> 'object'
       or jsonb_typeof(e.value -> 'path') is distinct from 'string'
       or not private.content_path_ok(e.value ->> 'path')
       or split_part(e.value ->> 'path', '/', 1) <> new.kind
       or split_part(e.value ->> 'path', '/', 2) <> new.id then
      raise exception 'content_invalid' using errcode = 'P0001';
    end if;
  end loop;
  -- 지킬 것: 기본 스킨·기본 글꼴은 숨기지 못하고 값은 0
  if (new.kind, new.id) in (('skin', 'green'), ('font', 'default')) then
    if new.status <> 'active' then
      raise exception 'content_protected' using errcode = 'P0001';
    end if;
    if coalesce(new.data ->> 'price', '0') <> '0' then
      raise exception 'content_protected' using errcode = 'P0001';
    end if;
  end if;
  -- 작물 이름은 농장 저장의 키라서 바꾸지 못함
  if new.kind = 'crop' then
    if jsonb_typeof(new.data -> 'name') is distinct from 'string' or char_length(new.data ->> 'name') not between 1 and 20 then
      raise exception 'content_invalid' using errcode = 'P0001';
    end if;
    if tg_op = 'UPDATE' and (old.data ->> 'name') is distinct from (new.data ->> 'name') then
      raise exception 'crop_name_immutable' using errcode = 'P0001';
    end if;
    if exists (select 1 from public.content c
                where c.kind = 'crop' and c.id <> new.id and c.data ->> 'name' = new.data ->> 'name') then
      raise exception 'crop_name_taken' using errcode = 'P0001';
    end if;
  end if;
  if tg_op = 'INSERT' then
    new.rev := 1;
    new.updated_at := now();
    new.updated_by := auth.uid();
    new.effective_at := private.policy_at(new.effective_at, is_user);
    new.prev := null;
  elsif (new.data, new.files, new.status, new.sort) is distinct from (old.data, old.files, old.status, old.sort) then
    at := new.effective_at;
    if at is not distinct from old.effective_at and old.effective_at <= now() + interval '90 seconds' then
      at := null;                                    -- 보내지 않음: 기본 시각
    end if;
    new.effective_at := private.policy_at(at, is_user);
    new.prev := case when old.effective_at <= now()
                     then jsonb_build_object('data', old.data, 'files', old.files, 'status', old.status, 'sort', old.sort)
                     else old.prev end;
    new.rev := old.rev + 1;
    new.updated_at := now();
    new.updated_by := auth.uid();
  elsif new.effective_at is distinct from old.effective_at and old.effective_at > now() then
    new.effective_at := private.policy_at(new.effective_at, is_user);   -- 예약 시각만 다시
    new.prev := old.prev;
    new.rev := old.rev + 1;
    new.updated_at := now();
    new.updated_by := auth.uid();
  else
    new.effective_at := old.effective_at;
    new.prev := old.prev;
    new.rev := old.rev;
    new.updated_at := old.updated_at;
    new.updated_by := old.updated_by;
  end if;
  return new;
end
$$;

grant insert (effective_at) on public.content to authenticated;
grant update (effective_at) on public.content to authenticated;

-- ---------------------------------------------------------------------------
-- 정책 번호를 올리는 트리거 (줄 단위: 실제로 바뀐 줄이 있을 때만)
-- ---------------------------------------------------------------------------
create trigger policy_bump_ins after insert on public.content
  for each row execute function private.policy_bump();
create trigger policy_bump_upd after update on public.content
  for each row when (old.rev is distinct from new.rev) execute function private.policy_bump();

create trigger policy_bump_ins after insert on public.pets
  for each row execute function private.policy_bump();
create trigger policy_bump_upd after update on public.pets
  for each row when (old.rev is distinct from new.rev) execute function private.policy_bump();

create trigger policy_bump after insert or update or delete on public.rate_schedule
  for each row execute function private.policy_bump();

create trigger policy_bump after insert on public.seasons
  for each row execute function private.policy_bump();

create trigger policy_bump_ins_del after insert or delete on public.app_config
  for each row execute function private.policy_bump();
create trigger policy_bump_upd after update on public.app_config
  for each row when (old.value is distinct from new.value) execute function private.policy_bump();

-- ---------------------------------------------------------------------------
-- C. 받아 간 사람 수
-- ---------------------------------------------------------------------------
create table public.policy_seen (
  user_id     uuid primary key references auth.users (id) on delete cascade,
  version     bigint not null check (version >= 0),
  app_version text check (char_length(app_version) <= 20),
  seen_at     timestamptz not null default now()
);
alter table public.policy_seen enable row level security;
revoke all on public.policy_seen from anon, authenticated;
grant select, insert, update, delete on public.policy_seen to service_role;

-- 로그인한 앱: 새 정책 번호를 적용했을 때와 켜 있는 동안 5분마다. 돌려주는 것은 policy_head() 와 같은 모양.
create function public.policy_seen(p_version bigint, p_app_version text)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  me   uuid := auth.uid();
  head bigint;
  av   text := nullif(btrim(coalesce(p_app_version, '')), '');
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  select s.version into head from public.policy_head_state s where s.id = 1;
  if p_version is null or p_version < 0 or p_version > coalesce(head, 0)
     or char_length(coalesce(av, '')) > 20 then
    raise exception 'policy_invalid' using errcode = 'P0001';
  end if;
  insert into public.policy_seen as ps (user_id, version, app_version, seen_at)
  values (me, p_version, av, now())
  on conflict (user_id) do update
    set version = excluded.version, app_version = excluded.app_version, seen_at = excluded.seen_at;
  return jsonb_build_object('version', coalesce(head, 0), 'now', now());
end
$$;

-- 관리자: 지금 정책 번호, 다음 예약, 켜 있는 사람(15분 안에 알림) 중 지금 번호를 받은 사람 수
create function public.admin_policy_status()
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
declare
  head bigint;
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  select s.version into head from public.policy_head_state s where s.id = 1;
  head := coalesce(head, 0);
  return jsonb_build_object(
    'version', head,
    'now', now(),
    'rates_next', (select jsonb_build_object('rates', private.clean_rates(r.rates), 'at', r.effective_at)
                     from public.rate_schedule r where r.effective_at > now()
                    order by r.effective_at, r.id limit 1),
    'content_next', coalesce((select jsonb_agg(jsonb_build_object('kind', c.kind, 'id', c.id, 'at', c.effective_at)
                                               order by c.effective_at, c.kind, c.id)
                                from public.content c where c.effective_at > now()), '[]'::jsonb),
    'online', (select count(*) from public.policy_seen ps where ps.seen_at >= now() - interval '15 minutes'),
    'seen', (select count(*) from public.policy_seen ps
              where ps.seen_at >= now() - interval '15 minutes' and ps.version >= head),
    'users', coalesce((select jsonb_agg(jsonb_build_object('nickname', u.nickname, 'version', u.version,
                                                           'app_version', u.app_version, 'seen_at', u.seen_at)
                                        order by u.seen_at desc)
                         from (select p.nickname, ps.version, ps.app_version, ps.seen_at
                                 from public.policy_seen ps left join public.profiles p using (user_id)
                                where ps.seen_at >= now() - interval '15 minutes'
                                order by ps.seen_at desc limit 500) u), '[]'::jsonb));
end
$$;

-- ---------------------------------------------------------------------------
-- 실행 권한
-- ---------------------------------------------------------------------------
revoke all on function private.policy_bump(), private.policy_at(timestamptz, boolean), private.rate_spec(),
  private.clean_rates(jsonb), private.rates_at(timestamptz)
  from public, anon, authenticated;
-- 콘텐츠 쓰기 검사 트리거(로그인한 사용자 권한으로 돎)가 부름
grant execute on function private.policy_at(timestamptz, boolean) to authenticated;

revoke all on function public.policy_head(), public.game_policy(), public.admin_set_rates(jsonb, timestamptz),
  public.policy_seen(bigint, text), public.admin_policy_status()
  from public, anon, authenticated;
grant execute on function public.policy_head(), public.game_policy() to anon, authenticated;
grant execute on function public.admin_set_rates(jsonb, timestamptz), public.policy_seen(bigint, text),
  public.admin_policy_status() to authenticated;
