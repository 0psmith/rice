-- 쌀먹 온라인 기능: 계정(프로필), 기록 동기화, 친구·순위, 서버 펫.
-- 설계: docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md, docs/adr/0004-온라인-Supabase.md
-- 오류는 errcode P0001 과 짧은 영어 코드(message)로 냅니다. 목록은 docs/online-setup.md 의 "오류 코드".
-- 모든 표는 RLS를 켜고, 열어 줄 것만 정책과 권한(grant)으로 엽니다.
-- 개인정보: 농장 기록에는 키를 누른 "횟수"만 있습니다. 어떤 키를 눌렀는지는 어디에도 저장하지 않습니다.

-- ---------------------------------------------------------------------------
-- private 스키마: API(PostgREST)에 드러나지 않는 도우미 함수
-- ---------------------------------------------------------------------------
create schema if not exists private;
revoke all on schema private from public;
-- 정책(RLS) 안에서 도우미 함수를 부르려면 로그인한 사용자에게 스키마 사용 권한이 있어야 합니다.
-- private 스키마는 API에 노출되지 않으므로 RPC로는 부를 수 없습니다.
grant usage on schema private to authenticated;

-- ---------------------------------------------------------------------------
-- 표
-- ---------------------------------------------------------------------------

-- 프로필: 닉네임과 권한. 다른 사용자에게는 닉네임만 보입니다(이메일은 Auth에만 있음).
create table public.profiles (
  user_id     uuid primary key references auth.users (id) on delete cascade,
  nickname    text not null,
  role        text not null default 'user' check (role in ('user', 'pet_admin', 'owner')),
  public_rank boolean not null default true,
  created_at  timestamptz not null default now(),
  constraint profiles_nickname_length check (char_length(nickname) between 2 and 12)
);
-- 닉네임은 대소문자를 가리지 않고 겹치면 안 됩니다.
create unique index profiles_nickname_lower_key on public.profiles (lower(nickname));

-- 기록: 한 사람당 한 줄. updated_at 은 서버 시계(한 기기만 쓰기 판단에 씀).
create table public.saves (
  user_id     uuid primary key default auth.uid() references auth.users (id) on delete cascade,
  farm        jsonb not null,
  level       int not null default 1,
  total       bigint not null default 0,
  app_version text,
  device_id   text,
  device_name text,
  updated_at  timestamptz not null default now(),
  constraint saves_farm_object check (jsonb_typeof(farm) = 'object'),
  constraint saves_farm_size check (pg_column_size(farm) <= 262144),
  constraint saves_level_range check (level >= 1),
  constraint saves_total_range check (total >= 0),
  constraint saves_text_length check (
    coalesce(char_length(app_version), 0) <= 32
    and coalesce(char_length(device_id), 0) <= 100
    and coalesce(char_length(device_name), 0) <= 100)
);

-- 순위·친구 농장용 요약. saves 트리거만 씁니다.
create table public.stats (
  user_id      uuid primary key references auth.users (id) on delete cascade,
  nickname     text,
  level        int,
  total        bigint,
  animal_count int,
  animals      text[],
  skin         text,
  flagged      boolean not null default false,
  updated_at   timestamptz
);

-- 친구 관계. 두 사람 사이에는 한 줄만 (방향 상관없이).
create table public.friendships (
  id         bigint generated always as identity primary key,
  requester  uuid not null references auth.users (id) on delete cascade,
  addressee  uuid not null references auth.users (id) on delete cascade,
  status     text not null default 'pending' check (status in ('pending', 'accepted')),
  created_at timestamptz default now(),
  constraint friendships_not_self check (requester <> addressee)
);
create unique index friendships_pair_key
  on public.friendships (least(requester, addressee), greatest(requester, addressee));
create index friendships_addressee_idx on public.friendships (addressee);

-- 서버 펫. 지우지 않고 status 를 'hidden' 으로 바꿉니다.
-- weight 는 animals.json 처럼 소수(0.1, 0.5)도 씁니다.
-- motions 모양: {"walk": {"path": "<id>/<id>_walk_32px.gif", "size": 32, "frames": 8, "fps": 10}, "idle": {...},
--               "rest": {...}, "sheet": {"path": "<id>/<id>_sheet.png"}}  (sheet 는 선택)
create table public.pets (
  id         text primary key check (id ~ '^[a-z0-9_]{1,32}$'),
  name       text not null check (char_length(name) between 1 and 40),
  weight     double precision not null default 1 check (weight > 0 and weight <= 1000),
  status     text not null default 'active' check (status in ('active', 'hidden')),
  fps        int check (fps is null or fps between 1 and 60),
  motions    jsonb not null default '{}'::jsonb,
  rev        int not null default 1,
  created_by uuid default auth.uid() references auth.users (id) on delete set null,
  updated_at timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- 도우미 함수 (private)
-- ---------------------------------------------------------------------------

-- 사용자의 권한 ('user' / 'pet_admin' / 'owner', 프로필이 없으면 null)
create function private.role_of(uid uuid)
returns text
language sql stable security definer set search_path = ''
as $$
  select p.role from public.profiles p where p.user_id = uid
$$;

-- 지금 로그인한 사람이 펫을 관리할 수 있는지
create function private.is_pet_admin()
returns boolean
language sql stable security definer set search_path = ''
as $$
  select coalesce(private.role_of(auth.uid()) in ('pet_admin', 'owner'), false)
$$;

-- 두 사람이 수락된 친구인지
create function private.are_friends(a uuid, b uuid)
returns boolean
language sql stable security definer set search_path = ''
as $$
  select exists (
    select 1 from public.friendships f
    where f.status = 'accepted'
      and least(f.requester, f.addressee) = least(a, b)
      and greatest(f.requester, f.addressee) = greatest(a, b))
$$;

-- 전체 순위 공개를 켰는지
create function private.is_public(uid uuid)
returns boolean
language sql stable security definer set search_path = ''
as $$
  select coalesce((select p.public_rank from public.profiles p where p.user_id = uid), false)
$$;

-- 저장소 pets 버킷 경로 검사: "<펫 id>/<펫 id>_무엇.gif|png" 한 단계만
create function private.pet_path_ok(path text)
returns boolean
language sql immutable set search_path = ''
as $$
  select coalesce(
    path ~ '^[a-z0-9_]{1,32}/[a-z0-9_]{1,80}\.(gif|png)$'
    and starts_with(split_part(path, '/', 2), split_part(path, '/', 1) || '_'),
    false)
$$;

-- 권한 순서 (합치기에서 높은 쪽을 고를 때)
create function private.role_rank(r text)
returns int
language sql immutable set search_path = ''
as $$
  select case r when 'owner' then 3 when 'pet_admin' then 2 when 'user' then 1 else 0 end
$$;


-- ---------------------------------------------------------------------------
-- 트리거
-- ---------------------------------------------------------------------------

-- 닉네임: 앞뒤 공백을 자르고, 길이·보이지 않는 글자·중복을 검사합니다.
create function private.profiles_check_nickname()
returns trigger
language plpgsql security definer set search_path = ''
as $$
begin
  new.nickname := btrim(coalesce(new.nickname, ''), E' \t\r\n　');
  if char_length(new.nickname) < 2 or char_length(new.nickname) > 12
     or new.nickname ~ E'[[:cntrl:]­​-‏ -‮⁠-⁤﻿]' then
    raise exception 'nickname_invalid' using errcode = 'P0001';
  end if;
  if exists (select 1 from public.profiles p
             where lower(p.nickname) = lower(new.nickname) and p.user_id <> new.user_id) then
    raise exception 'nickname_taken' using errcode = 'P0001';
  end if;
  return new;
end
$$;

create trigger profiles_check_nickname
  before insert or update of nickname on public.profiles
  for each row execute function private.profiles_check_nickname();

-- 닉네임이 바뀌면 순위 요약(stats)의 닉네임도 맞춥니다.
create function private.profiles_sync_stats()
returns trigger
language plpgsql security definer set search_path = ''
as $$
begin
  update public.stats s set nickname = new.nickname
  where s.user_id = new.user_id and s.nickname is distinct from new.nickname;
  return null;
end
$$;

create trigger profiles_sync_stats
  after insert or update of nickname on public.profiles
  for each row execute function private.profiles_sync_stats();

-- 기록 시각은 언제나 서버 시계
create function private.saves_touch()
returns trigger
language plpgsql set search_path = ''
as $$
begin
  new.updated_at := now();
  return new;
end
$$;

create trigger saves_touch
  before insert or update on public.saves
  for each row execute function private.saves_touch();

-- 기록이 올라오면 순위 요약을 만듭니다.
-- 동물: farm.animals 의 {id: 마릿수} 중 1마리 이상인 id. 스킨: farm.skin.
-- 치트 표시: 지난번 이후 늘어난 total 이 (지난 초 * 50 + 1000) 보다 크면 flagged = true (막지는 않음, 한 번 켜지면 유지).
create function private.saves_to_stats()
returns trigger
language plpgsql security definer set search_path = ''
as $$
declare
  prev      public.stats;
  ids       text[];
  allowed   numeric;
  is_flag   boolean := false;
begin
  select coalesce(array_agg(e.key order by e.key), '{}')
    into ids
    from jsonb_each(case when jsonb_typeof(new.farm -> 'animals') = 'object'
                         then new.farm -> 'animals' else '{}'::jsonb end) e
   where e.key ~ '^[a-z0-9_]{1,32}$'
     and jsonb_typeof(e.value) = 'number'
     and (e.value #>> '{}')::numeric >= 1;

  select * into prev from public.stats s where s.user_id = new.user_id;
  if found then
    is_flag := prev.flagged;
    if prev.updated_at is not null and prev.total is not null then
      allowed := greatest(extract(epoch from (now() - prev.updated_at)), 0) * 50 + 1000;
      if new.total - prev.total > allowed then
        is_flag := true;
      end if;
    end if;
  end if;

  insert into public.stats as s (user_id, nickname, level, total, animal_count, animals, skin, flagged, updated_at)
  values (new.user_id,
          (select p.nickname from public.profiles p where p.user_id = new.user_id),
          new.level, new.total, cardinality(ids), ids,
          left(case when jsonb_typeof(new.farm -> 'skin') = 'string' then new.farm ->> 'skin' end, 32),
          is_flag, now())
  on conflict (user_id) do update
    set nickname = excluded.nickname, level = excluded.level, total = excluded.total,
        animal_count = excluded.animal_count, animals = excluded.animals, skin = excluded.skin,
        flagged = excluded.flagged, updated_at = excluded.updated_at;
  return null;
end
$$;

create trigger saves_to_stats
  after insert or update on public.saves
  for each row execute function private.saves_to_stats();

-- 펫: id 는 바꿀 수 없고, 내용이 바뀌면 rev 를 올리고 updated_at 을 새로 씁니다.
-- 모션 검사: 아는 칸(walk/idle/rest/sheet)만, 각 칸은 "<id>/<id>_..." 경로를 가진 객체여야 합니다.
create function private.pets_before_write()
returns trigger
language plpgsql set search_path = ''
as $$
declare
  e record;
begin
  if tg_op = 'UPDATE' and new.id is distinct from old.id then
    raise exception 'pet_id_immutable' using errcode = 'P0001';
  end if;
  if jsonb_typeof(new.motions) <> 'object' then
    raise exception 'pet_invalid' using errcode = 'P0001';
  end if;
  for e in select * from jsonb_each(new.motions) loop
    if e.key not in ('walk', 'idle', 'rest', 'sheet')
       or jsonb_typeof(e.value) <> 'object'
       or jsonb_typeof(e.value -> 'path') is distinct from 'string'
       or not private.pet_path_ok(e.value ->> 'path')
       or split_part(e.value ->> 'path', '/', 1) <> new.id then
      raise exception 'pet_invalid' using errcode = 'P0001';
    end if;
  end loop;
  if tg_op = 'INSERT' then
    new.rev := 1;
    new.updated_at := now();
  elsif (new.name, new.weight, new.status, new.fps, new.motions)
        is distinct from (old.name, old.weight, old.status, old.fps, old.motions) then
    new.rev := old.rev + 1;
    new.updated_at := now();
  else
    new.rev := old.rev;
    new.updated_at := old.updated_at;
  end if;
  return new;
end
$$;

create trigger pets_before_write
  before insert or update on public.pets
  for each row execute function private.pets_before_write();

-- ---------------------------------------------------------------------------
-- RLS 와 권한
-- Supabase 는 public 의 새 표를 anon/authenticated 에게 모두 열어 두므로, 먼저 다 거두고 필요한 것만 줍니다.
-- ---------------------------------------------------------------------------
alter table public.profiles    enable row level security;
alter table public.saves       enable row level security;
alter table public.stats       enable row level security;
alter table public.friendships enable row level security;
alter table public.pets        enable row level security;

revoke all on public.profiles, public.saves, public.stats, public.friendships, public.pets from anon, authenticated;
-- service_role(Edge Function 의 관리자 키)은 RLS를 건너뜁니다. 새 프로젝트가 표를 자동으로 열지 않게 설정돼 있어도 되게 직접 줍니다.
grant select, insert, update, delete on public.profiles, public.saves, public.stats, public.friendships, public.pets
  to service_role;

-- profiles: 로그인한 사람은 모두 읽기. 본인은 닉네임과 공개 여부만 고침. 만들기는 본인(role 은 기본값 'user'만).
grant select on public.profiles to authenticated;
grant insert (user_id, nickname, public_rank) on public.profiles to authenticated;
grant update (nickname, public_rank) on public.profiles to authenticated;

create policy "profiles: 로그인한 사람은 읽기" on public.profiles
  for select to authenticated using (true);
create policy "profiles: 본인 것만 만들기" on public.profiles
  for insert to authenticated
  with check (user_id = (select auth.uid()) and role = 'user');
create policy "profiles: 본인 것만 고치기" on public.profiles
  for update to authenticated
  using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

-- saves: 본인 것만 읽고 쓰기 (지우기는 계정 삭제로만)
grant select, insert, update on public.saves to authenticated;

create policy "saves: 본인 것만 읽기" on public.saves
  for select to authenticated using (user_id = (select auth.uid()));
create policy "saves: 본인 것만 만들기" on public.saves
  for insert to authenticated with check (user_id = (select auth.uid()));
create policy "saves: 본인 것만 고치기" on public.saves
  for update to authenticated
  using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

-- stats: 본인, 수락된 친구, 전체 순위 공개를 켠 사람만 보임. 쓰기는 트리거만.
grant select on public.stats to authenticated;

create policy "stats: 본인·친구·공개" on public.stats
  for select to authenticated
  using (user_id = (select auth.uid())
         or private.are_friends((select auth.uid()), user_id)
         or private.is_public(user_id));

-- friendships: 당사자만 보고 지움. 요청·수락은 RPC로만.
grant select, delete on public.friendships to authenticated;

create policy "friendships: 당사자만 읽기" on public.friendships
  for select to authenticated
  using ((select auth.uid()) in (requester, addressee));
create policy "friendships: 당사자만 지우기" on public.friendships
  for delete to authenticated
  using ((select auth.uid()) in (requester, addressee));

-- pets: 모두(로그인 안 한 사람 포함) 읽기. 만들기·고치기는 pet_admin/owner. 지우기는 없음(숨기기로).
grant select on public.pets to anon, authenticated;
grant insert (id, name, weight, status, fps, motions) on public.pets to authenticated;
grant update (id, name, weight, status, fps, motions) on public.pets to authenticated;

create policy "pets: 모두 읽기" on public.pets
  for select to anon, authenticated using (true);
create policy "pets: 펫 담당만 만들기" on public.pets
  for insert to authenticated with check (private.is_pet_admin());
create policy "pets: 펫 담당만 고치기" on public.pets
  for update to authenticated
  using (private.is_pet_admin()) with check (private.is_pet_admin());

-- ---------------------------------------------------------------------------
-- 저장소: pets 버킷 (공개 읽기, 2MB, GIF·PNG)
-- ---------------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('pets', 'pets', true, 2097152, array['image/gif', 'image/png'])
on conflict (id) do update
  set public = excluded.public,
      file_size_limit = excluded.file_size_limit,
      allowed_mime_types = excluded.allowed_mime_types;

create policy "pets 버킷: 모두 읽기" on storage.objects
  for select to anon, authenticated
  using (bucket_id = 'pets');
create policy "pets 버킷: 펫 담당만 올리기" on storage.objects
  for insert to authenticated
  with check (bucket_id = 'pets' and private.is_pet_admin() and private.pet_path_ok(name));
create policy "pets 버킷: 펫 담당만 바꾸기" on storage.objects
  for update to authenticated
  using (bucket_id = 'pets' and private.is_pet_admin())
  with check (bucket_id = 'pets' and private.is_pet_admin() and private.pet_path_ok(name));

-- ---------------------------------------------------------------------------
-- RPC (public, 로그인한 사람용)
-- ---------------------------------------------------------------------------

-- 내 프로필 (없으면 null). 표 모양(composite)으로 돌려주면 PostgREST 가 빈 값을 {"user_id": null, ...} 로
-- 보내므로, JSON 으로 돌려줘서 없을 때 응답 본문이 그대로 null 이 되게 합니다.
create function public.my_profile()
returns jsonb
language sql stable security invoker set search_path = ''
as $$
  select to_jsonb(p) from public.profiles p where p.user_id = auth.uid()
$$;

-- 내 프로필 만들기
create function public.create_profile(nickname text)
returns public.profiles
language plpgsql security definer set search_path = ''
as $$
declare
  me  uuid := auth.uid();
  res public.profiles;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if exists (select 1 from public.profiles p where p.user_id = me) then
    raise exception 'profile_exists' using errcode = 'P0001';
  end if;
  begin
    insert into public.profiles (user_id, nickname) values (me, create_profile.nickname)
    returning * into res;
  exception when unique_violation then
    raise exception 'nickname_taken' using errcode = 'P0001';
  end;
  return res;
end
$$;

-- 권한 바꾸기 (owner만). 마지막 owner는 내릴 수 없습니다.
create function public.set_role(target uuid, new_role text)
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
  if new_role is null or new_role not in ('user', 'pet_admin', 'owner') then
    raise exception 'role_invalid' using errcode = 'P0001';
  end if;
  -- owner 들을 잠가서 동시에 둘이 서로를 내리는 일을 막습니다.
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

-- 닉네임 앞부분으로 찾기 (대소문자 무시, 최대 20명)
create function public.find_profiles(query text)
returns table (user_id uuid, nickname text, role text)
language sql stable security invoker set search_path = ''
as $$
  select p.user_id, p.nickname, p.role
    from public.profiles p
   where char_length(btrim(coalesce(query, ''))) >= 1
     and lower(p.nickname) like
         replace(replace(replace(lower(btrim(query)), '\', '\\'), '%', '\%'), '_', '\_') || '%'
   order by char_length(p.nickname), lower(p.nickname)
   limit 20
$$;

-- 친구 요청. 상대가 이미 나에게 요청해 두었으면 바로 수락합니다.
create function public.send_friend_request(target uuid)
returns public.friendships
language plpgsql security definer set search_path = ''
as $$
declare
  me  uuid := auth.uid();
  res public.friendships;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if not exists (select 1 from public.profiles p where p.user_id = me) then
    raise exception 'no_profile' using errcode = 'P0001';
  end if;
  if target = me then
    raise exception 'self' using errcode = 'P0001';
  end if;
  if target is null or not exists (select 1 from public.profiles p where p.user_id = target) then
    raise exception 'not_found' using errcode = 'P0001';
  end if;

  select * into res from public.friendships f
   where least(f.requester, f.addressee) = least(me, target)
     and greatest(f.requester, f.addressee) = greatest(me, target)
   for update;
  if found then
    if res.status = 'accepted' then
      raise exception 'already_friends' using errcode = 'P0001';
    elsif res.requester = me then
      raise exception 'already_requested' using errcode = 'P0001';
    end if;
    update public.friendships f set status = 'accepted' where f.id = res.id returning * into res;
    return res;
  end if;

  if (select count(*) from public.friendships f where f.requester = me and f.status = 'pending') >= 50 then
    raise exception 'too_many_requests' using errcode = 'P0001';
  end if;
  begin
    insert into public.friendships (requester, addressee) values (me, target) returning * into res;
  exception when unique_violation then
    raise exception 'already_requested' using errcode = 'P0001';
  end;
  return res;
end
$$;

-- 받은 요청에 답하기 (거절 = 지움)
create function public.respond_friend_request(request_id bigint, accept boolean)
returns void
language plpgsql security definer set search_path = ''
as $$
declare
  me uuid := auth.uid();
begin
  perform 1 from public.friendships f
   where f.id = request_id and f.addressee = me and f.status = 'pending'
   for update;
  if not found then
    raise exception 'not_found' using errcode = 'P0001';
  end if;
  if accept then
    update public.friendships f set status = 'accepted' where f.id = request_id;
  else
    delete from public.friendships f where f.id = request_id;
  end if;
end
$$;

-- 친구 끊기 (보낸 요청 취소도 이것으로). 없으면 아무 일도 하지 않습니다.
create function public.remove_friend(other uuid)
returns void
language plpgsql security definer set search_path = ''
as $$
declare
  me uuid := auth.uid();
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  delete from public.friendships f
   where least(f.requester, f.addressee) = least(me, other)
     and greatest(f.requester, f.addressee) = greatest(me, other);
end
$$;

-- 내 친구와 요청 목록 (닉네임 포함). direction: 'friend' / 'incoming'(받은 요청) / 'outgoing'(보낸 요청)
create function public.my_friends()
returns table (id bigint, user_id uuid, nickname text, status text, direction text, created_at timestamptz)
language sql stable security definer set search_path = ''
as $$
  select f.id,
         o.uid,
         p.nickname,
         f.status,
         case when f.status = 'accepted' then 'friend'
              when f.addressee = auth.uid() then 'incoming'
              else 'outgoing' end,
         f.created_at
    from public.friendships f
    cross join lateral (select case when f.requester = auth.uid() then f.addressee else f.requester end as uid) o
    left join public.profiles p on p.user_id = o.uid
   where auth.uid() in (f.requester, f.addressee)
   order by f.status, lower(p.nickname)
$$;

-- 순위표. scope 'global' = 전체 순위 공개를 켠 사람(치트 표시 제외), 'friends' = 나와 수락된 친구.
-- 레벨, 총 입력 순. 같은 레벨·같은 입력이면 같은 순위(rank).
create function public.leaderboard(scope text, lim int default 50)
returns table (rank bigint, user_id uuid, nickname text, level int, total bigint, animal_count int, skin text)
language plpgsql stable security definer set search_path = ''
as $$
#variable_conflict use_column
declare
  me uuid := auth.uid();
  n  int := least(greatest(coalesce(lim, 50), 1), 100);
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if scope = 'global' then
    return query
      select rank() over (order by s.level desc, s.total desc), s.user_id, p.nickname, s.level, s.total,
             s.animal_count, s.skin
        from public.stats s
        join public.profiles p on p.user_id = s.user_id
       where p.public_rank and not s.flagged
       order by s.level desc, s.total desc, lower(p.nickname)
       limit n;
  elsif scope = 'friends' then
    return query
      select rank() over (order by s.level desc, s.total desc), s.user_id, p.nickname, s.level, s.total,
             s.animal_count, s.skin
        from public.stats s
        join public.profiles p on p.user_id = s.user_id
       where s.user_id = me or private.are_friends(me, s.user_id)
       order by s.level desc, s.total desc, lower(p.nickname)
       limit n;
  else
    raise exception 'scope_invalid' using errcode = 'P0001';
  end if;
end
$$;

-- 친구(또는 나)의 농장 요약 (stats 한 줄을 JSON 으로). 기록을 올린 적이 없으면 null.
create function public.friend_farm(other uuid)
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
declare
  me uuid := auth.uid();
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if other is distinct from me and not private.are_friends(me, other) then
    raise exception 'not_friend' using errcode = 'P0001';
  end if;
  return (select to_jsonb(s) from public.stats s where s.user_id = other);
end
$$;

-- ---------------------------------------------------------------------------
-- 계정 정리 (Edge Function 이 service role 로만 부름)
-- ---------------------------------------------------------------------------

-- 계정 합치기: secondary 의 친구·권한(·기록)을 primary 로 옮기고, secondary 의 프로필·기록·순위 줄을 지웁니다.
-- auth 사용자 삭제는 Edge Function 이 이 다음에 합니다. 같은 인자로 다시 불러도 안전합니다.
create function private.merge_accounts(p_primary uuid, p_secondary uuid, keep_save text)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  pp        public.profiles;
  sp        public.profiles;
  new_role  text;
  sec_save  public.saves;
  was_flag  boolean;
  kept      text := 'primary';
  r         public.friendships;
  other     uuid;
  existing  public.friendships;
begin
  if p_primary is null or p_secondary is null
     or not exists (select 1 from auth.users u where u.id = p_primary)
     or not exists (select 1 from auth.users u where u.id = p_secondary) then
    raise exception 'not_found' using errcode = 'P0001';
  end if;
  if p_primary = p_secondary then
    raise exception 'same_user' using errcode = 'P0001';
  end if;
  if keep_save is null or keep_save not in ('primary', 'secondary') then
    raise exception 'keep_save_invalid' using errcode = 'P0001';
  end if;

  -- 프로필과 권한 (높은 쪽: owner > pet_admin > user)
  select * into pp from public.profiles p where p.user_id = p_primary for update;
  select * into sp from public.profiles p where p.user_id = p_secondary for update;
  if pp.user_id is null and sp.user_id is not null then
    update public.profiles p set user_id = p_primary where p.user_id = p_secondary;
  elsif pp.user_id is not null and sp.user_id is not null then
    new_role := case when private.role_rank(sp.role) > private.role_rank(pp.role) then sp.role else pp.role end;
    delete from public.profiles p where p.user_id = p_secondary;
    update public.profiles p set role = new_role where p.user_id = p_primary;
  end if;

  -- 친구 관계
  for r in select * from public.friendships f
            where p_secondary in (f.requester, f.addressee) for update loop
    other := case when r.requester = p_secondary then r.addressee else r.requester end;
    if other = p_primary then
      delete from public.friendships f where f.id = r.id;
      continue;
    end if;
    select * into existing from public.friendships f
     where least(f.requester, f.addressee) = least(p_primary, other)
       and greatest(f.requester, f.addressee) = greatest(p_primary, other)
     for update;
    if found then
      if r.status = 'accepted' and existing.status = 'pending' then
        update public.friendships f set status = 'accepted' where f.id = existing.id;
      end if;
      delete from public.friendships f where f.id = r.id;
    else
      update public.friendships f
         set requester = case when f.requester = p_secondary then p_primary else f.requester end,
             addressee = case when f.addressee = p_secondary then p_primary else f.addressee end
       where f.id = r.id;
    end if;
  end loop;

  -- 기록
  select coalesce((select s.flagged from public.stats s where s.user_id = p_primary), false)
      or coalesce((select s.flagged from public.stats s where s.user_id = p_secondary), false)
    into was_flag;
  if keep_save = 'secondary' then
    select * into sec_save from public.saves s where s.user_id = p_secondary;
    if sec_save.user_id is not null then
      insert into public.saves as s (user_id, farm, level, total, app_version, device_id, device_name)
      values (p_primary, sec_save.farm, sec_save.level, sec_save.total,
              sec_save.app_version, sec_save.device_id, sec_save.device_name)
      on conflict (user_id) do update
        set farm = excluded.farm, level = excluded.level, total = excluded.total,
            app_version = excluded.app_version, device_id = excluded.device_id,
            device_name = excluded.device_name;
      kept := 'secondary';
      -- 옮긴 기록 때문에 total 이 크게 뛰었다고 치트 표시가 켜지지 않게, 두 계정의 원래 표시로 되돌립니다.
      update public.stats s set flagged = was_flag where s.user_id = p_primary;
    end if;
  end if;
  delete from public.saves s where s.user_id = p_secondary;
  delete from public.stats s where s.user_id = p_secondary;
  update public.stats s
     set nickname = (select p.nickname from public.profiles p where p.user_id = p_primary)
   where s.user_id = p_primary;

  -- 만든 펫과 올린 파일의 주인을 primary 로 (파일 주인이 남아 있으면 사용자를 지울 수 없음)
  update public.pets pt set created_by = p_primary where pt.created_by = p_secondary;
  update storage.objects o set owner = p_primary, owner_id = p_primary::text
   where o.owner_id = p_secondary::text or o.owner = p_secondary;

  return jsonb_build_object(
    'role', (select p.role from public.profiles p where p.user_id = p_primary),
    'kept_save', kept);
end
$$;

-- Edge Function 이 PostgREST 로 부를 수 있게 public 에 둔 입구. service_role 만 실행할 수 있습니다.
create function public.admin_merge_accounts(p_primary uuid, p_secondary uuid, keep_save text)
returns jsonb
language sql security definer set search_path = ''
as $$
  select private.merge_accounts(p_primary, p_secondary, keep_save)
$$;

-- 계정 삭제 준비: pets 버킷 파일은 공용이라 지우지 않고 주인만 비웁니다(주인이 남아 있으면 사용자를 지울 수 없음).
-- 다른 버킷의 그 사람 파일 목록을 돌려주면 Edge Function 이 Storage API 로 지웁니다.
create function public.admin_prepare_delete(target uuid)
returns table (bucket_id text, name text)
language plpgsql security definer set search_path = ''
as $$
begin
  update storage.objects o set owner = null, owner_id = null
   where o.bucket_id = 'pets' and (o.owner_id = target::text or o.owner = target);
  return query
    select o.bucket_id, o.name from storage.objects o
     where o.bucket_id <> 'pets' and (o.owner_id = target::text or o.owner = target);
end
$$;

-- ---------------------------------------------------------------------------
-- 함수 실행 권한: 기본으로 모두에게 열린 것을 거두고 필요한 사람에게만
-- ---------------------------------------------------------------------------
revoke all on function
  public.my_profile(), public.create_profile(text), public.set_role(uuid, text), public.find_profiles(text),
  public.send_friend_request(uuid), public.respond_friend_request(bigint, boolean), public.remove_friend(uuid),
  public.my_friends(), public.leaderboard(text, int), public.friend_farm(uuid),
  public.admin_merge_accounts(uuid, uuid, text), public.admin_prepare_delete(uuid)
  from public, anon, authenticated;

grant execute on function
  public.my_profile(), public.create_profile(text), public.set_role(uuid, text), public.find_profiles(text),
  public.send_friend_request(uuid), public.respond_friend_request(bigint, boolean), public.remove_friend(uuid),
  public.my_friends(), public.leaderboard(text, int), public.friend_farm(uuid)
  to authenticated;

grant execute on function
  public.admin_merge_accounts(uuid, uuid, text), public.admin_prepare_delete(uuid)
  to service_role;

-- private 함수: 모두 거두고, 정책(RLS)에서 쓰는 도우미만 로그인한 사용자에게 엽니다.
-- (merge_accounts 같은 함수는 service_role 도 직접 부르지 않고 public.admin_* 입구로만 부릅니다.)
revoke all on all functions in schema private from public, anon, authenticated, service_role;
alter default privileges in schema private revoke execute on functions from public;
grant execute on function private.role_of(uuid) to authenticated;
grant execute on function private.is_pet_admin() to authenticated;
grant execute on function private.are_friends(uuid, uuid) to authenticated;
grant execute on function private.is_public(uuid) to authenticated;
grant execute on function private.pet_path_ok(text) to authenticated;
