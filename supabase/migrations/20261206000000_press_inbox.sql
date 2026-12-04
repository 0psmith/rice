-- 같은 계정으로 여러 기기에서 동시에 치기 (2.5). 설계: docs/plans/2026-12-04-온라인-계정-동기화-친구-펫서버.md
-- "변경: 여러 기기에서 같이 치기", 앱 쪽: src/ssalmeok/net/sync.py
--
-- - 주 기기: saves.device_id 인 기기. 농장을 바꾸고 saves 를 올리는 것은 주 기기뿐입니다.
-- - 같이 치는 기기: 키 입력·클릭 "횟수"만 press_inbox 에 보냅니다 (push_presses). 어떤 키인지는 보내지 않습니다.
--   press_inbox 는 기기마다 "누적" 횟수이고 서버에서 줄이지 않습니다.
-- - 주 기기는 press_inbox 를 읽고(RLS, 본인 줄만), 기기마다 어디까지 반영했는지를 saves.absorbed 에 농장과 같이 올립니다.
--   반영한 농장과 반영 위치가 한 줄에 한 번에 저장되므로, 응답이 끊기거나 주 기기가 바뀌어도 두 번 세거나 잃지 않습니다.
-- - touch_save: 주 기기가 아무것도 치지 않을 때도 "켜 있음"(saves.updated_at)을 새로 합니다.
-- - saves_to_stats 를 바꿉니다: 기기 표시·시각만 바뀐 저장은 순위 요약을 건드리지 않고(치트 검사 기준 시각도 그대로),
--   치트 검사에서 같이 친 횟수(이번 저장에서 반영 위치가 늘어난 만큼, 실제로 받은 누적까지만)를 빼 줍니다.
-- 오류는 지금처럼 errcode P0001 과 짧은 영어 코드(message)입니다. 목록은 docs/online-setup.md 의 "오류 코드".

-- ---------------------------------------------------------------------------
-- saves.absorbed: 주 기기가 기기마다 반영한 위치 {"<device_id>": {"presses": n, "clicks": m}}
-- ---------------------------------------------------------------------------
alter table public.saves
  add column absorbed jsonb not null default '{}'::jsonb;
alter table public.saves
  add constraint saves_absorbed_object
  check (jsonb_typeof(absorbed) = 'object' and pg_column_size(absorbed) <= 16384);

-- ---------------------------------------------------------------------------
-- press_inbox: 같이 치는 기기의 우편함 (한 사람, 한 기기에 한 줄, 누적)
-- ---------------------------------------------------------------------------
create table public.press_inbox (
  user_id     uuid not null references auth.users (id) on delete cascade,
  device_id   text not null,
  device_name text,
  presses     bigint not null default 0,      -- 보낸 키 입력 누적
  clicks      bigint not null default 0,      -- 보낸 클릭 누적
  seq         bigint not null default 0,      -- 마지막으로 더한 묶음 번호 (같은 묶음을 다시 보내면 더하지 않음)
  updated_at  timestamptz not null default now(),
  primary key (user_id, device_id),
  constraint press_inbox_counts check (presses >= 0 and clicks >= 0 and seq >= 0),
  constraint press_inbox_text_length check (
    char_length(device_id) between 1 and 100 and coalesce(char_length(device_name), 0) <= 100)
);

alter table public.press_inbox enable row level security;
revoke all on public.press_inbox from anon, authenticated;
grant select, insert, update, delete on public.press_inbox to service_role;
-- 읽기만 본인 줄. 쓰기는 push_presses(SECURITY DEFINER)로만.
grant select on public.press_inbox to authenticated;
create policy "press_inbox: 본인 것만 읽기" on public.press_inbox
  for select to authenticated using (user_id = (select auth.uid()));

-- ---------------------------------------------------------------------------
-- 도우미 (private)
-- ---------------------------------------------------------------------------

-- 반영 위치 칸 하나의 키 입력 수 ({"presses": n, ...} -> n, 모양이 틀리면 0)
create function private.absorbed_presses(v jsonb)
returns numeric
language sql immutable set search_path = ''
as $$
  select case when jsonb_typeof(v) = 'object' and jsonb_typeof(v -> 'presses') = 'number'
              then greatest((v ->> 'presses')::numeric, 0) else 0 end
$$;

-- ---------------------------------------------------------------------------
-- RPC
-- ---------------------------------------------------------------------------

-- 같이 치는 기기가 밀린 횟수를 보냅니다. 누적에 더하고 {presses, clicks, seq, applied} 를 돌려줍니다.
-- p_seq: 묶음 번호(1부터 늘림). 이미 받은 번호 이하면 더하지 않고 applied=false 와 지금 누적을 돌려줍니다
--        (응답을 못 받아 같은 묶음을 다시 보낸 경우). null 이면 번호 없이 늘 더합니다.
-- 한 번에 키 입력 200000, 클릭 20000 까지. 지난번 보낸 뒤 흐른 시간에 비해 너무 많으면(초당 50 + 1000,
-- 처음 보는 기기는 1시간으로 봄) 순위 요약에 치트 표시만 남깁니다 (막지는 않음, saves_to_stats 와 같은 기준).
-- 한 사람의 기기 줄은 20개까지: 새 기기가 오면 가장 오래 보내지 않은 줄을 지웁니다.
create function public.push_presses(p_device_id text, p_device_name text, p_presses bigint, p_clicks bigint,
                                    p_seq bigint default null)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  me      uuid := auth.uid();
  cur     public.press_inbox;
  elapsed numeric;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  if p_device_id is null or char_length(p_device_id) not between 1 and 100 then
    raise exception 'device_invalid' using errcode = 'P0001';
  end if;
  if p_presses is null or p_clicks is null or p_presses < 0 or p_clicks < 0 or (p_seq is not null and p_seq < 1) then
    raise exception 'presses_invalid' using errcode = 'P0001';
  end if;
  if p_presses > 200000 or p_clicks > 20000 then
    raise exception 'presses_too_many' using errcode = 'P0001';
  end if;

  select * into cur from public.press_inbox b
   where b.user_id = me and b.device_id = p_device_id
   for update;
  if found then
    elapsed := greatest(extract(epoch from (now() - cur.updated_at)), 0);
  else
    delete from public.press_inbox b
     where b.user_id = me
       and b.device_id in (select x.device_id from public.press_inbox x
                            where x.user_id = me
                            order by x.updated_at desc, x.device_id
                            offset 19);
    insert into public.press_inbox (user_id, device_id, device_name)
    values (me, p_device_id, left(p_device_name, 100))
    on conflict (user_id, device_id) do nothing;
    select * into cur from public.press_inbox b
     where b.user_id = me and b.device_id = p_device_id
     for update;
    elapsed := 3600;
  end if;

  if p_seq is not null and p_seq <= cur.seq then
    return jsonb_build_object('presses', cur.presses, 'clicks', cur.clicks, 'seq', cur.seq, 'applied', false);
  end if;

  if p_presses > elapsed * 50 + 1000 then
    update public.stats s set flagged = true where s.user_id = me;
  end if;

  update public.press_inbox b
     set presses = b.presses + p_presses,
         clicks = b.clicks + p_clicks,
         seq = coalesce(p_seq, b.seq),
         device_name = coalesce(left(p_device_name, 100), b.device_name),
         updated_at = now()
   where b.user_id = me and b.device_id = p_device_id
  returning * into cur;
  return jsonb_build_object('presses', cur.presses, 'clicks', cur.clicks, 'seq', cur.seq, 'applied', true);
end
$$;

-- 주 기기가 "켜 있음"만 새로 합니다 (기록은 그대로). 이 기기가 주 기기(saves.device_id)일 때만 고치고 새 시각을,
-- 아니면(다른 기기가 이어 받았거나 기록이 없음) null 을 돌려줍니다.
-- 트리거: saves_touch 가 시각을 정하고, saves_version_guard 는 버전이 그대로라 통과, saves_to_stats 는 농장이 그대로라 건너뜀.
create function public.touch_save(p_device_id text)
returns timestamptz
language plpgsql security invoker set search_path = ''
as $$
declare
  t timestamptz;
begin
  if auth.uid() is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  update public.saves s set updated_at = now()
   where s.user_id = auth.uid() and s.device_id = p_device_id
  returning s.updated_at into t;
  return t;
end
$$;

-- ---------------------------------------------------------------------------
-- 순위 요약 트리거 바꾸기 (20261204000000_init.sql 의 것을 대신함)
-- ---------------------------------------------------------------------------
-- 기록이 올라오면 순위 요약을 만듭니다.
-- 동물: farm.animals 의 {id: 마릿수} 중 1마리 이상인 id. 스킨: farm.skin.
-- 치트 표시: 지난번 이후 늘어난 total 이 (지난 초 * 50 + 1000 + 같이 친 횟수) 보다 크면 flagged = true
-- (막지는 않음, 한 번 켜지면 유지). 같이 친 횟수 = 이번 저장에서 반영 위치(absorbed)가 늘어난 만큼, 기기마다 우편함 누적까지만.
-- 농장·총 입력·레벨이 그대로인 저장(touch_save, 주 기기 이어 받기)은 아무것도 하지 않습니다.
create or replace function private.saves_to_stats()
returns trigger
language plpgsql security definer set search_path = ''
as $$
declare
  prev      public.stats;
  ids       text[];
  allowed   numeric;
  is_flag   boolean := false;
  shared    numeric := 0;
  old_abs   jsonb := '{}'::jsonb;
  new_abs   jsonb := '{}'::jsonb;
begin
  if tg_op = 'UPDATE' and new.farm is not distinct from old.farm and new.total is not distinct from old.total
     and new.level is not distinct from old.level then
    return null;
  end if;

  if tg_op = 'UPDATE' and jsonb_typeof(old.absorbed) = 'object' then
    old_abs := old.absorbed;
  end if;
  if jsonb_typeof(new.absorbed) = 'object' then
    new_abs := new.absorbed;
  end if;
  select coalesce(sum(greatest(least(private.absorbed_presses(n.value), b.presses::numeric)
                               - private.absorbed_presses(old_abs -> n.key), 0)), 0)
    into shared
    from jsonb_each(new_abs) n
    join public.press_inbox b on b.user_id = new.user_id and b.device_id = n.key;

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
      allowed := greatest(extract(epoch from (now() - prev.updated_at)), 0) * 50 + 1000 + shared;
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

-- ---------------------------------------------------------------------------
-- 함수 실행 권한
-- ---------------------------------------------------------------------------
revoke all on function public.push_presses(text, text, bigint, bigint, bigint), public.touch_save(text)
  from public, anon, authenticated;
grant execute on function public.push_presses(text, text, bigint, bigint, bigint), public.touch_save(text)
  to authenticated;
revoke all on function private.absorbed_presses(jsonb) from public, anon, authenticated, service_role;
