-- 매크로 막기 속도 기준: 초당 60 -> 90 (앱의 core/balance/macro.py PRESS_CAP 과 같게, 주인 결정 2026-12-04).
-- 앱이 1초에 90번까지 세므로, 서버도 지난번 이후 늘어난 총 입력을 (지난 초 * 90 + 1000 + 같이 친 횟수) 까지 봐줍니다.
-- 바뀐 것은 숫자 하나뿐이고, 아래 두 함수는 그 숫자만 바꿔 그대로 다시 만든 것입니다:
--   private.saves_to_stats  (20261210000000_tamper_guard.sql 의 것)
--   public.push_presses     (20261207000000_macro_guard.sql 의 것)
-- 예전 앱(초당 60까지 셈)은 그대로 씁니다: 한도가 늘기만 해서 새로 표시되는 사람은 없음.
create or replace function private.saves_to_stats()
returns trigger
language plpgsql security definer set search_path = ''
as $$
declare
  prev      public.stats;
  ids       text[];
  allowed   numeric;
  is_flag   boolean := false;
  reason    text;
  shared    numeric := 0;
  old_abs   jsonb := '{}'::jsonb;
  new_abs   jsonb := '{}'::jsonb;
  today     date := (now() at time zone 'Asia/Seoul')::date;
  d_start   date;
  d_base    bigint;
  d_allow   bigint;
  dev       text;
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
    reason := prev.flag_reason;
    -- 속도
    if prev.updated_at is not null and prev.total is not null then
      allowed := greatest(extract(epoch from (now() - prev.updated_at)), 0) * 90 + 1000 + shared;
      if new.total - prev.total > allowed and not is_flag then
        is_flag := true;
        reason := 'speed';
      end if;
    end if;
    -- 하루 상한
    if prev.day_start is distinct from today or prev.day_base is null or prev.day_allow is null then
      d_start := today;
      d_base := coalesce(prev.total, new.total);
      d_allow := 500000 * (1 + coalesce(floor(greatest(extract(epoch from (now() - prev.updated_at)), 0) / 86400), 0));
    else
      d_start := prev.day_start;
      d_base := prev.day_base;
      d_allow := prev.day_allow;
    end if;
    if new.total - d_base > d_allow and not is_flag then
      is_flag := true;
      reason := 'day';
    end if;
  else
    -- 처음 올린 기록: 지난 기록이 없으니 크기만 봄
    d_start := today;
    d_base := new.total;
    d_allow := 500000;
    if new.total > 1000000 then
      is_flag := true;
      reason := 'first';
    end if;
  end if;

  -- 레벨이 총 입력으로 갈 수 없는 높이
  if not is_flag and new.level > private.level_cap(new.total) then
    is_flag := true;
    reason := 'level';
  end if;

  -- 앱이 남긴 디버그·파일 변경 표시
  dev := case when jsonb_typeof(new.farm -> 'dev') = 'string' then new.farm ->> 'dev' end;
  if not is_flag and dev in ('debug', 'edited') then
    is_flag := true;
    reason := dev;
  end if;

  insert into public.stats as s (user_id, nickname, level, total, animal_count, animals, skin, flagged, flag_reason,
                                 updated_at, day_start, day_base, day_allow)
  values (new.user_id,
          (select p.nickname from public.profiles p where p.user_id = new.user_id),
          new.level, new.total, cardinality(ids), ids,
          left(case when jsonb_typeof(new.farm -> 'skin') = 'string' then new.farm ->> 'skin' end, 32),
          is_flag, case when is_flag then reason end, now(), d_start, d_base, d_allow)
  on conflict (user_id) do update
    set nickname = excluded.nickname, level = excluded.level, total = excluded.total,
        animal_count = excluded.animal_count, animals = excluded.animals, skin = excluded.skin,
        flagged = excluded.flagged, flag_reason = excluded.flag_reason, updated_at = excluded.updated_at,
        day_start = excluded.day_start, day_base = excluded.day_base, day_allow = excluded.day_allow;
  return null;
end
$$;

create or replace function public.push_presses(p_device_id text, p_device_name text, p_presses bigint, p_clicks bigint,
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

  if p_presses > elapsed * 90 + 1000 then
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

revoke all on function public.push_presses(text, text, bigint, bigint, bigint) from public, anon, authenticated;
grant execute on function public.push_presses(text, text, bigint, bigint, bigint) to authenticated;