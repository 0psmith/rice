-- 운영 우편: 관리자가 보석·코인·물건(상점에서 파는 것과 동물, 또는 글만)을 여러 닉네임이나 전체에게 보냄 (이슈 #69, 주인 결정 2026-12-06)
-- 설계: docs/plans/2026-12-06-운영-우편.md
--
-- 1. 표: mail(보낸 우편 한 통: 제목·글·보석·코인·물건·기한·받는 사람 수), mail_box(받는 사람마다 한 줄: mail_id, user_id, claimed_at).
--    전체에게 보낼 때도 보내는 순간 있던 계정(auth.users)마다 mail_box 줄을 만듦 (fan-out). 그래서 '보낸 때 있던 계정만'이
--    저절로 지켜지고, 받기는 내 줄의 claimed_at 이 null 일 때만 채우는 update 하나라 한 사람이 두 번 받지 못함.
-- 2. mail_inbox() -> {"now", "mail": [운영 우편 최근 30], "arcade": [오락실 주간 보상 최근 30]} (로그인한 사람).
--    새 앱은 1분마다 이것 하나만 부름. arcade 칸은 arcade_mailbox() 와 같은 줄에 created_at 을 더한 것이고, 그 전에 끝난 주를
--    정산함(정산이 없을 때는 색인으로 몇 줄만 보는 싼 확인). 예전 앱(2.9.0)은 그대로 arcade_mailbox / arcade_inbox / arcade_claim 을 씀.
-- 3. mail_claim(p_ids) -> 이번에 받음으로 바꾼 수. 내 줄이고, 아직 받지 않았고, 기한이 없거나 지나지 않은 것만.
-- 4. 관리(관리자·주인): admin_mail_recipients(닉네임 목록, 전체) -> {"count", "missing"} (보내기 전 확인),
--    admin_send_mail(...) -> {"id", "recipients"}, admin_mail_list() -> 최근 보낸 우편 30통 (받은 사람 수 포함).
--    값 범위: 제목 1~40자, 글 0~500자, 보석 0~1000, 코인 0~10,000,000, 물건 0~20줄,
--    닉네임 1~100개, 기한 없음 또는 지금부터 10분 뒤 ~ 365일 안.
--    오류 이름: not_admin, mail_invalid, mail_to_invalid, mail_unknown_nickname (detail 에 모르는 닉네임을 ', ' 로), mail_expiry_invalid.
-- 물건(items): [{"kind", "id", "n"}] 최대 20줄. kind 는 정해진 목록(private.mail_items_ok), id 는 '' 또는 '^[a-z0-9_]{1,32}$'
--    모양만, n 은 1~100. 있는 물건인지는 서버가 보지 않음: 내장 스킨·동물 등은 서버 표에 없으므로 관리 창이 앱의 표(내장 + 서버
--    콘텐츠·펫)에서 고르게 하고, 받는 앱이 core/game.py 의 Game.grant 규칙으로 더함(이미 가졌거나 최대면 그 줄은 건너뜀).
-- 우편 보상은 앱이 이 컴퓨터 농장에 더하고(농장 arcade.claimed 에 10^12 + 우편 번호를 적음) 저장한 뒤 mail_claim 을 부름.
-- 서버는 농장의 보석·코인을 보지 않음 (오락실 주간 보상과 같은 알고 있는 빈틈).
-- 표는 모두 RLS 를 켜고 정책을 두지 않음: 사용자는 RPC 로만 씀.

-- ---------------------------------------------------------------------------
-- 표
-- ---------------------------------------------------------------------------
-- 물건 목록 검사: 배열, 20줄 이하, 줄마다 {"kind": 정해진 종류, "id": '' 또는 id 모양, "n": 1~100 정수} (다른 칸 없음)
create function private.mail_items_ok(p_items jsonb)
returns boolean
language sql immutable set search_path = ''
as $$
  select p_items is not null and jsonb_typeof(p_items) = 'array' and jsonb_array_length(p_items) <= 20
     and not exists (
       select 1 from jsonb_array_elements(p_items) e(v)
        where jsonb_typeof(e.v) <> 'object'
           or (select count(*) from jsonb_object_keys(e.v)) <> 3
           or jsonb_typeof(e.v -> 'kind') is distinct from 'string'
           or (e.v ->> 'kind') not in ('animal', 'skin', 'effect', 'font', 'crop', 'level', 'auto', 'basket',
                                       'boost', 'lboost', 'slot', 'walk_slot')
           or jsonb_typeof(e.v -> 'id') is distinct from 'string'
           or (e.v ->> 'id') !~ '^[a-z0-9_]{0,32}$'
           or jsonb_typeof(e.v -> 'n') is distinct from 'number'
           or (e.v ->> 'n') !~ '^[0-9]{1,3}$'
           or (e.v ->> 'n')::int not between 1 and 100)
$$;

create table public.mail (
  id         bigint generated always as identity primary key,
  title      text not null check (char_length(title) between 1 and 40),
  body       text not null default '' check (char_length(body) <= 500),
  gems       int not null default 0 check (gems between 0 and 1000),
  coins      bigint not null default 0 check (coins between 0 and 10000000),
  items      jsonb not null default '[]' check (private.mail_items_ok(items)),   -- [{"kind", "id", "n"}] (Game.grant)
  to_all     boolean not null default false,
  recipients int not null default 0 check (recipients >= 0),
  created_at timestamptz not null default now(),
  expires_at timestamptz,
  created_by uuid references auth.users (id) on delete set null
);
alter table public.mail enable row level security;
revoke all on public.mail from anon, authenticated;
grant select, insert, update, delete on public.mail to service_role;

create table public.mail_box (
  mail_id    bigint not null references public.mail (id) on delete cascade,
  user_id    uuid not null references auth.users (id) on delete cascade,
  claimed_at timestamptz,
  primary key (user_id, mail_id)
);
create index mail_box_mail_idx on public.mail_box (mail_id);
alter table public.mail_box enable row level security;
revoke all on public.mail_box from anon, authenticated;
grant select, insert, update, delete on public.mail_box to service_role;

-- ---------------------------------------------------------------------------
-- 도우미
-- ---------------------------------------------------------------------------
-- 닉네임 목록 정리: 앞뒤 공백을 빼고, 빈 것은 버리고, 대소문자만 다른 것은 하나로 (처음 쓴 모양을 남김)
create function private.mail_names(p_names text[])
returns text[]
language sql immutable set search_path = ''
as $$
  select coalesce(array_agg(n order by i), '{}'::text[])
    from (select distinct on (lower(btrim(x.v, E' \t\r\n　'))) btrim(x.v, E' \t\r\n　') as n, x.i
            from unnest(coalesce(p_names, '{}'::text[])) with ordinality as x(v, i)
           where x.v is not null and btrim(x.v, E' \t\r\n　') <> ''
           order by lower(btrim(x.v, E' \t\r\n　')), x.i) d
$$;

-- 받는 사람 확인: 전체면 지금 있는 계정 수, 아니면 닉네임마다 계정을 찾아 찾은 수와 못 찾은 닉네임.
-- 받는 사람이 없거나(전체가 아니고 닉네임이 0개) 닉네임이 100개를 넘으면 'mail_to_invalid'.
create function private.mail_targets(p_names text[], p_all boolean)
returns table (user_id uuid, missing text)
language plpgsql stable security definer set search_path = ''
as $$
declare
  names text[] := private.mail_names(p_names);
begin
  if coalesce(p_all, false) then
    return query select u.id, null::text from auth.users u;
    return;
  end if;
  if cardinality(names) = 0 or cardinality(names) > 100 then
    raise exception 'mail_to_invalid' using errcode = 'P0001';
  end if;
  return query
    select p.user_id, case when p.user_id is null then n.v end
      from unnest(names) with ordinality as n(v, i)
      left join public.profiles p on lower(p.nickname) = lower(n.v)
     order by n.i;
end
$$;

-- ---------------------------------------------------------------------------
-- 읽기·받기 (로그인한 사람)
-- ---------------------------------------------------------------------------
-- 우편함 → {"now": 서버 시각,
--   "mail": [{id, title, body, gems, coins, items, created_at, expires_at, claimed_at}] 운영 우편 최근 30 (id 내림차순),
--   "arcade": [{id, game, week, rank, gems, created_at, claimed_at}] 오락실 주간 보상 최근 30 (id 내림차순)}.
-- 오락실은 모든 게임의 끝난 주를 먼저 정산함 (arcade_mailbox 와 같음).
create function public.mail_inbox()
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  me uuid := auth.uid();
  g  text;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  for g in select distinct s.game from private.arcade_game_spec() s order by 1 loop
    perform private.arcade_settle(g);
  end loop;
  return jsonb_build_object(
    'now', now(),
    'mail', coalesce((select jsonb_agg(jsonb_build_object('id', m.id, 'title', m.title, 'body', m.body, 'gems', m.gems,
                                                          'coins', m.coins, 'items', m.items,
                                                          'created_at', m.created_at,
                                                          'expires_at', m.expires_at, 'claimed_at', b.claimed_at)
                                       order by m.id desc)
                        from (select x.mail_id, x.claimed_at from public.mail_box x where x.user_id = me
                               order by x.mail_id desc limit 30) b
                        join public.mail m on m.id = b.mail_id), '[]'::jsonb),
    'arcade', coalesce((select jsonb_agg(jsonb_build_object('id', t.id, 'game', t.game, 'week', t.week, 'rank', t.rank,
                                                            'gems', t.gems, 'created_at', t.created_at,
                                                            'claimed_at', t.claimed_at)
                                         order by t.id desc)
                          from (select * from public.arcade_inbox i where i.user_id = me
                                 order by i.id desc limit 30) t), '[]'::jsonb));
end
$$;

-- 운영 우편 받음 표시 → 이번에 받음으로 바뀐 수 (내 것, 아직 받지 않음, 기한이 없거나 지나지 않은 것만)
create function public.mail_claim(p_ids bigint[])
returns int
language plpgsql security definer set search_path = ''
as $$
declare
  me uuid := auth.uid();
  n  int;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  update public.mail_box b set claimed_at = now()
    from public.mail m
   where m.id = b.mail_id and b.user_id = me and b.mail_id = any (coalesce(p_ids, '{}'::bigint[]))
     and b.claimed_at is null and (m.expires_at is null or m.expires_at > now());
  get diagnostics n = row_count;
  return n;
end
$$;

-- ---------------------------------------------------------------------------
-- 관리 (관리자·주인)
-- ---------------------------------------------------------------------------
-- 보내기 전 확인 → {"count": 받을 계정 수, "missing": [모르는 닉네임]} (아무것도 쓰지 않음)
create function public.admin_mail_recipients(p_nicknames text[], p_all boolean default false)
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  return (select jsonb_build_object('count', count(distinct t.user_id),
                                    'missing', coalesce(jsonb_agg(t.missing) filter (where t.missing is not null), '[]'::jsonb))
            from private.mail_targets(p_nicknames, p_all) t);
end
$$;

-- 보내기 → {"id", "recipients"}. 모르는 닉네임이 하나라도 있으면 아무에게도 보내지 않고 'mail_unknown_nickname'
-- (detail = 모르는 닉네임을 ', ' 로 이은 글). p_all 이면 닉네임은 보지 않음.
create function public.admin_send_mail(p_title text, p_body text, p_gems int, p_coins bigint,
                                       p_nicknames text[], p_all boolean, p_expires_at timestamptz default null,
                                       p_items jsonb default '[]')
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  v_title text := btrim(coalesce(p_title, ''), E' \t\r\n　');
  v_body  text := rtrim(replace(coalesce(p_body, ''), E'\r\n', E'\n'), E' \t\n');
  ids     uuid[];
  miss    text;
  mid     bigint;
  n       int;
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  if char_length(v_title) not between 1 and 40 or char_length(v_body) > 500
     or p_gems is null or p_gems not between 0 and 1000 or p_coins is null or p_coins not between 0 and 10000000
     or not private.mail_items_ok(coalesce(p_items, '[]'::jsonb)) then
    raise exception 'mail_invalid' using errcode = 'P0001';
  end if;
  if p_expires_at is not null
     and (p_expires_at < now() + interval '10 minutes' or p_expires_at > now() + interval '365 days') then
    raise exception 'mail_expiry_invalid' using errcode = 'P0001';
  end if;
  select array_agg(distinct t.user_id) filter (where t.user_id is not null), string_agg(t.missing, ', ')
    into ids, miss
    from private.mail_targets(p_nicknames, p_all) t;
  if miss is not null then
    raise exception 'mail_unknown_nickname' using errcode = 'P0001', detail = miss;
  end if;
  insert into public.mail (title, body, gems, coins, items, to_all, expires_at, created_by)
    values (v_title, v_body, p_gems, p_coins, coalesce(p_items, '[]'::jsonb), coalesce(p_all, false), p_expires_at, auth.uid())
    returning id into mid;
  insert into public.mail_box (mail_id, user_id)
    select mid, u from unnest(coalesce(ids, '{}'::uuid[])) as u
    on conflict do nothing;
  get diagnostics n = row_count;
  update public.mail set recipients = n where id = mid;
  perform private.admin_note('mail_send', jsonb_build_object('id', mid, 'title', v_title, 'gems', p_gems, 'coins', p_coins,
                                                             'items', coalesce(p_items, '[]'::jsonb),
                                                             'to_all', coalesce(p_all, false), 'recipients', n,
                                                             'expires_at', p_expires_at));
  return jsonb_build_object('id', mid, 'recipients', n);
end
$$;

-- 최근 보낸 우편 30통 → [{id, title, body, gems, coins, items, to_all, recipients, claimed, created_at, expires_at, by}] (id 내림차순)
create function public.admin_mail_list()
returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  return coalesce((select jsonb_agg(jsonb_build_object('id', m.id, 'title', m.title, 'body', m.body, 'gems', m.gems,
                                                       'coins', m.coins, 'items', m.items,
                                                       'to_all', m.to_all, 'recipients', m.recipients,
                                                       'claimed', (select count(*) from public.mail_box b
                                                                    where b.mail_id = m.id and b.claimed_at is not null),
                                                       'created_at', m.created_at, 'expires_at', m.expires_at,
                                                       'by', (select p.nickname from public.profiles p where p.user_id = m.created_by))
                                    order by m.id desc)
                     from (select * from public.mail x order by x.id desc limit 30) m), '[]'::jsonb);
end
$$;

-- ---------------------------------------------------------------------------
-- 실행 권한
-- ---------------------------------------------------------------------------
revoke all on function private.mail_items_ok(jsonb), private.mail_names(text[]), private.mail_targets(text[], boolean) from public, anon, authenticated;
revoke all on function public.mail_inbox(), public.mail_claim(bigint[]), public.admin_mail_recipients(text[], boolean),
  public.admin_send_mail(text, text, int, bigint, text[], boolean, timestamptz, jsonb), public.admin_mail_list()
  from public, anon, authenticated;
grant execute on function public.mail_inbox(), public.mail_claim(bigint[]), public.admin_mail_recipients(text[], boolean),
  public.admin_send_mail(text, text, int, bigint, text[], boolean, timestamptz, jsonb), public.admin_mail_list()
  to authenticated;
