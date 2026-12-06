-- 환영 우편: 기본 동물 달팽이(snail) 1마리 (이슈 #112, 주인 결정 2026-12-06)
--
-- 1. 표 private.mail_welcome(mail_id): 새 계정(프로필)이 생길 때마다 넣어 줄 운영 우편 목록. 지금은 이 마이그레이션이 만든
--    '달팽이 선물' 한 통. 나중에 다른 환영 우편을 더하거나(줄 추가) 그만 줄 때(줄 삭제)도 이 표만 고치면 됨.
-- 2. 우편 한 통(public.mail): 보낸 사람 없음(created_by null = 서버가 보냄), 전체(to_all), 기한 없음,
--    물건 [{"kind": "animal", "id": "snail", "n": 1}]. 달팽이 그림·정보는 서버 펫(pets 표)에 있고 앱 내장에는 없음.
--    받는 앱은 Game.grant 로 넣고, 아직 받지 못한 펫이어도 농장에 id 로 남아 펫을 받으면 보임.
-- 3. 지금 프로필이 있는 계정마다 mail_box 줄을 넣고 recipients 를 그 수로 (관리자 전체 우편과 같은 fan-out).
--    프로필이 없는 계정(닉네임을 아직 정하지 않음)은 아래 트리거로 프로필을 만들 때 받음: 한 계정이 한 번만 받음.
-- 4. 트리거 profiles_welcome_mail (after insert on profiles): 새 프로필의 계정에 mail_welcome 의 우편(기한이 지나지 않은 것)을
--    넣음. 이미 있으면 그대로(on conflict do nothing), 넣은 만큼 recipients 를 늘림. 넣은 줄은 기존 트리거 mail_box_ring 이
--    실시간 알림(mail, kind 'ops')도 보냄.
-- 5. mail_inbox() 를 다시 만들어 운영 우편 줄에 'sender' 칸을 더함: 보낸 사람이 없는 우편(서버가 보냄)은 'SYSTEM', 관리자가 보낸
--    우편은 null. 칸을 더하기만 하므로 예전 앱(모르는 칸은 버림)은 그대로 보통 운영 우편으로 보고 받음.
-- 한 번만 돌리는 마이그레이션이지만, 같은 일을 두 번 해도 우편이 두 통 생기지 않게 mail_welcome 이 비었을 때만 우편을 만듦.

-- ---------------------------------------------------------------------------
-- 표
-- ---------------------------------------------------------------------------
create table private.mail_welcome (
  mail_id    bigint primary key references public.mail (id) on delete cascade,
  created_at timestamptz not null default now()
);
revoke all on private.mail_welcome from public, anon, authenticated;

-- ---------------------------------------------------------------------------
-- 달팽이 환영 우편 한 통 + 지금 프로필이 있는 계정에게
-- ---------------------------------------------------------------------------
do $$
declare
  mid bigint;
  n   int;
begin
  if exists (select 1 from private.mail_welcome) then
    return;
  end if;
  insert into public.mail (title, body, items, to_all, created_by)
    values ('달팽이 선물',
            E'쌀먹에 오신 것을 환영해요!\n새 기본 동물 달팽이를 한 마리 보내 드려요.',
            '[{"kind": "animal", "id": "snail", "n": 1}]'::jsonb, true, null)
    returning id into mid;
  insert into private.mail_welcome (mail_id) values (mid);
  insert into public.mail_box (mail_id, user_id)
    select mid, p.user_id from public.profiles p
    on conflict do nothing;
  get diagnostics n = row_count;
  update public.mail set recipients = n where id = mid;
end
$$;

-- ---------------------------------------------------------------------------
-- 새 프로필에 환영 우편
-- ---------------------------------------------------------------------------
create function private.profiles_welcome_mail()
returns trigger
language plpgsql security definer set search_path = ''
as $$
declare
  w record;
begin
  for w in select m.id from private.mail_welcome x join public.mail m on m.id = x.mail_id
            where m.expires_at is null or m.expires_at > now()
            order by m.id loop
    insert into public.mail_box (mail_id, user_id) values (w.id, new.user_id)
      on conflict do nothing;
    if found then
      update public.mail set recipients = recipients + 1 where id = w.id;
    end if;
  end loop;
  return null;
end
$$;

create trigger profiles_welcome_mail
  after insert on public.profiles
  for each row execute function private.profiles_welcome_mail();

-- ---------------------------------------------------------------------------
-- 우편함: 운영 우편 줄에 보낸 사람('sender') 칸을 더함 (나머지는 20261222000000_mail.sql 과 같음)
-- ---------------------------------------------------------------------------
-- 우편함 → {"now": 서버 시각,
--   "mail": [{id, title, body, gems, coins, items, sender, created_at, expires_at, claimed_at}] 운영 우편 최근 30 (id 내림차순),
--           sender 는 서버가 보낸 우편(created_by 없음)이면 'SYSTEM', 관리자가 보냈으면 null,
--   "arcade": [{id, game, week, rank, gems, created_at, claimed_at}] 오락실 주간 보상 최근 30 (id 내림차순)}.
create or replace function public.mail_inbox()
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
                                                          'sender', case when m.created_by is null then 'SYSTEM' end,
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

-- ---------------------------------------------------------------------------
-- 실행 권한 (create or replace 는 권한을 그대로 두지만 같은 모양으로 다시 적음)
-- ---------------------------------------------------------------------------
revoke all on function private.profiles_welcome_mail() from public, anon, authenticated;
revoke all on function public.mail_inbox() from public, anon, authenticated;
grant execute on function public.mail_inbox() to authenticated;
