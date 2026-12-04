-- 서버 콘텐츠: 스킨·효과·글꼴·작물을 서버에서 관리합니다. 설계: docs/plans/2026-12-04-서버-콘텐츠.md
--
-- content 표 (kind, id): data(종류별 정보), files({칸: {path, sha, w, h, bytes}}), status(active/hidden), sort, rev.
-- 누구나(로그인 안 해도) 읽고, 관리자·주인만 만들고 고칩니다. 지우기는 없음(숨기기).
-- 종류별 정보의 자세한 검사(색, 가격, 작물 수치, 그림 크기)는 앱의 core/content.py 가 합니다.
-- 서버는 모양(종류, id, 칸 이름, 경로, 크기 한도)과 지킬 것(기본 스킨·글꼴은 숨기지 못함, 작물 이름은 못 바꿈)만 봅니다.
-- 그림·글꼴 파일은 공개 버킷 content 의 <kind>/<id>/<파일>.

create table public.content (
  kind       text not null check (kind in ('skin', 'effect', 'font', 'crop')),
  id         text not null check (id ~ '^[a-z0-9_]{1,32}$'),
  data       jsonb not null default '{}'::jsonb,
  files      jsonb not null default '{}'::jsonb,
  status     text not null default 'active' check (status in ('active', 'hidden')),
  sort       int not null default 0 check (sort between -100000 and 100000),
  rev        int not null default 1,
  updated_by uuid default auth.uid() references auth.users (id) on delete set null,
  updated_at timestamptz not null default now(),
  primary key (kind, id),
  constraint content_data_size check (pg_column_size(data) <= 65536),
  constraint content_files_size check (pg_column_size(files) <= 16384)
);
alter table public.content enable row level security;

-- 경로 검사: "<kind>/<id>/<파일>" 한 단계, 파일은 png/gif/ttf/otf
create function private.content_path_ok(path text)
returns boolean
language sql immutable set search_path = ''
as $$
  select coalesce(
    path ~ '^(skin|effect|font|crop)/[a-z0-9_]{1,32}/[a-z0-9_.-]{1,80}\.(png|gif|ttf|otf)$',
    false)
$$;

-- 칸 이름: 종류마다 정해 둔 것만
create function private.content_slots(k text)
returns text[]
language sql immutable set search_path = ''
as $$
  select case k
    when 'skin' then array['normal', 'mini']
    when 'effect' then array['normal', 'mini']
    when 'font' then array['font']
    when 'crop' then array['seed', 'growing', 'harvest']
    else array[]::text[] end
$$;

create function private.content_before_write()
returns trigger
language plpgsql set search_path = ''
as $$
declare
  e record;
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
  elsif (new.data, new.files, new.status, new.sort) is distinct from (old.data, old.files, old.status, old.sort) then
    new.rev := old.rev + 1;
    new.updated_at := now();
    new.updated_by := auth.uid();
  else
    new.rev := old.rev;
    new.updated_at := old.updated_at;
    new.updated_by := old.updated_by;
  end if;
  return new;
end
$$;

create trigger content_before_write
  before insert or update on public.content
  for each row execute function private.content_before_write();

revoke all on public.content from anon, authenticated;
grant select on public.content to anon, authenticated;
grant insert (kind, id, data, files, status, sort) on public.content to authenticated;
grant update (data, files, status, sort) on public.content to authenticated;
grant select, insert, update on public.content to service_role;

create policy "content: 모두 읽기" on public.content
  for select to anon, authenticated using (true);
create policy "content: 관리자만 만들기" on public.content
  for insert to authenticated with check (private.is_admin());
create policy "content: 관리자만 고치기" on public.content
  for update to authenticated
  using (private.is_admin()) with check (private.is_admin());

-- 관리 기록 (누가 무엇을 바꿨는지)
create function private.content_note()
returns trigger
language plpgsql security definer set search_path = ''
as $$
begin
  if tg_op = 'INSERT' or new.rev <> old.rev then
    insert into public.admin_log (by_user, action, detail)
    values (auth.uid(), 'content_' || lower(tg_op),
            jsonb_build_object('kind', new.kind, 'id', new.id, 'rev', new.rev, 'status', new.status));
  end if;
  return null;
end
$$;

create trigger content_note
  after insert or update on public.content
  for each row execute function private.content_note();

-- ---------------------------------------------------------------------------
-- 저장소: content 버킷 (공개 읽기, 10MB, PNG·GIF·글꼴)
-- ---------------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('content', 'content', true, 10485760,
        array['image/png', 'image/gif', 'font/ttf', 'font/otf', 'font/sfnt', 'application/font-sfnt',
              'application/x-font-ttf', 'application/x-font-otf', 'application/octet-stream'])
on conflict (id) do update
  set public = excluded.public,
      file_size_limit = excluded.file_size_limit,
      allowed_mime_types = excluded.allowed_mime_types;

create policy "content 버킷: 모두 읽기" on storage.objects
  for select to anon, authenticated
  using (bucket_id = 'content');
create policy "content 버킷: 관리자만 올리기" on storage.objects
  for insert to authenticated
  with check (bucket_id = 'content' and private.is_admin() and private.content_path_ok(name));
create policy "content 버킷: 관리자만 바꾸기" on storage.objects
  for update to authenticated
  using (bucket_id = 'content' and private.is_admin())
  with check (bucket_id = 'content' and private.is_admin() and private.content_path_ok(name));

revoke all on function private.content_path_ok(text), private.content_slots(text), private.content_before_write(),
  private.content_note()
  from public, anon, authenticated;
-- 정책(RLS)과 쓰기 검사 트리거가 로그인한 사용자 권한으로 부르는 도우미만 엽니다 (pets 의 pet_path_ok 와 같음)
grant execute on function private.content_path_ok(text), private.content_slots(text) to authenticated;
