-- 우편함에 흔들기 보석 칸 (웹 버전, 주인 결정 6). 설계: docs/plans/2026-12-05-웹-버전.md "흔들기 보석 보내기"
--
-- 같이 치는 기기(폰 웹)가 폰을 흔들어 얻은 보석을 주 기기로 보냅니다. 클릭은 주 기기에서 확률로 보석이 되므로
-- 이미 "정해진 보석 수"를 나르는 칸이 없었습니다. 그래서 우편함에 보석 칸을 더합니다.
--
-- 1. press_inbox.gems: 기기마다 보낸 보석 누적 (presses·clicks 와 같은 방식, 서버에서 줄이지 않음).
-- 2. saves.absorbed_gems: 주 기기가 기기마다 반영한 보석 위치 {"<device_id>": n}.
--    saves.absorbed 안에 넣지 않고 따로 둔 까닭: 예전 PC 앱의 clean_absorbed 가 모르는 칸을 버리고 다시 올리므로,
--    그 뒤 새 앱이 이미 넣은 보석을 또 넣게 됩니다(두 번 들어감). 새 칸은 예전 앱이 PATCH 에 넣지 않으므로 건드려지지 않습니다.
-- 3. push_presses 에 p_gems (기본 0, 0~100). 같은 p_seq 면 보석도 더하지 않습니다.
--    예전 PC 앱의 호출(p_gems 없음)은 이름 붙인 인자로 불러도 그대로 동작합니다(기본값 0).
--    돌려주는 것에 gems(누적)를 더합니다. 예전 앱은 모르는 칸을 무시합니다.
-- 속도 표시 규칙(초당 90 + 1000)은 20261213000000_press_rate.sql 의 것 그대로이고 보석은 보지 않습니다
-- (보석은 total 에 들어가지 않고 stats 도 건드리지 않으므로 saves_to_stats 는 바꾸지 않음).
-- 오류는 지금처럼 errcode P0001 과 짧은 영어 코드입니다. 새 코드는 없음 (presses_invalid, presses_too_many).

-- ---------------------------------------------------------------------------
-- 열
-- ---------------------------------------------------------------------------
alter table public.press_inbox
  add column gems bigint not null default 0;      -- 보낸 흔들기 보석 누적
alter table public.press_inbox
  add constraint press_inbox_gems check (gems >= 0);

alter table public.saves
  add column absorbed_gems jsonb not null default '{}'::jsonb;
alter table public.saves
  add constraint saves_absorbed_gems_object
  check (jsonb_typeof(absorbed_gems) = 'object' and pg_column_size(absorbed_gems) <= 16384);

-- ---------------------------------------------------------------------------
-- push_presses (20261213000000_press_rate.sql 의 것에 p_gems 만 더함)
-- ---------------------------------------------------------------------------
-- 인자가 하나 늘어 서명이 달라지므로 예전 서명은 지웁니다 (남기면 같은 이름 두 개가 불러 분간이 안 됨).
drop function public.push_presses(text, text, bigint, bigint, bigint);

-- p_gems: 이번 묶음의 흔들기 보석 (0 이상 100 이하, null 이면 presses_invalid, 넘으면 presses_too_many).
create function public.push_presses(p_device_id text, p_device_name text, p_presses bigint, p_clicks bigint,
                                    p_seq bigint default null, p_gems bigint default 0)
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
  if p_presses is null or p_clicks is null or p_gems is null or p_presses < 0 or p_clicks < 0 or p_gems < 0
     or (p_seq is not null and p_seq < 1) then
    raise exception 'presses_invalid' using errcode = 'P0001';
  end if;
  if p_presses > 200000 or p_clicks > 20000 or p_gems > 100 then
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
    return jsonb_build_object('presses', cur.presses, 'clicks', cur.clicks, 'gems', cur.gems, 'seq', cur.seq,
                              'applied', false);
  end if;

  if p_presses > elapsed * 90 + 1000 then
    update public.stats s set flagged = true where s.user_id = me;
  end if;

  update public.press_inbox b
     set presses = b.presses + p_presses,
         clicks = b.clicks + p_clicks,
         gems = b.gems + p_gems,
         seq = coalesce(p_seq, b.seq),
         device_name = coalesce(left(p_device_name, 100), b.device_name),
         updated_at = now()
   where b.user_id = me and b.device_id = p_device_id
  returning * into cur;
  return jsonb_build_object('presses', cur.presses, 'clicks', cur.clicks, 'gems', cur.gems, 'seq', cur.seq,
                            'applied', true);
end
$$;

revoke all on function public.push_presses(text, text, bigint, bigint, bigint, bigint) from public, anon, authenticated;
grant execute on function public.push_presses(text, text, bigint, bigint, bigint, bigint) to authenticated;
