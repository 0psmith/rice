-- !!! 게시 직전에만 올림 !!! (이슈 #162, 설계 docs/plans/2026-12-08-일일-퀘스트와-도전과제.md 5절·8절 12번)
-- 이 파일을 실제 서버에 올리는 순간 지금 배포된 앱은 오락실 판 보석을 받지 못합니다. 퀘스트·도전과제가 들어간 새 버전을 게시할 때
-- 버전 PR 머지 -> `npx supabase migration list` 확인 -> 이 파일까지 `db push` -> 태그 순서로 올리고, 그 전에는 올리지 않습니다.
-- (앞 파일 20261231000000_quests.sql 은 지금 앱을 깨지 않지만, 같은 게시 때 함께 올리는 것을 기본으로 합니다.)
--
-- 오락실 판 보석 없애기: 판 보석은 일일 퀘스트 '오락실 3회 완료'로 바뀜(주인 결정). 주간 1~3등 보상·정산·우편은 그대로입니다.
-- 1. arcade_finish: 보석은 늘 0 (arcade_daily 를 더 쓰지 않음). 돌려주는 칸은 예전과 같고(gems 0, cap_left 0) runs_today(오늘 퀘스트로 센 판 수)를 더함.
--    예전 앱의 _grant_server 는 min(0, 남은 수) = 0 을 줌.
-- 2. app_config 'arcade' 의 daily_cap 을 0 으로: 예전 앱은 이 설정을 받으면 오프라인·로그인 안 함 판에서도 남은 수 0 이라 보석을 주지 않음.
-- 3. admin_arcade_config: 들어온 gem_score·daily_cap 은 무시하고 daily_cap 0 을 지킴(예전 앱의 관리 창으로 되살리지 못하게).
--    설정 칸 자체(arcade_spec)는 예전 앱이 읽으므로 남김.

-- ---------------------------------------------------------------------------
-- 판 끝: 보석 0, runs_today 를 더함 (인자는 그대로)
-- ---------------------------------------------------------------------------
create or replace function public.arcade_finish(p_run_id bigint, p_score int, p_counts jsonb)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  me    uuid := auth.uid();
  run   public.arcade_runs;
  cfg   jsonb := private.arcade_cfg();
  secs  numeric;
  why   text;
  st    text;
  cur   date := private.arcade_week(0);
  best  int;
  rk    bigint;
begin
  if me is null then
    raise exception 'not_logged_in' using errcode = 'P0001';
  end if;
  select * into run from public.arcade_runs r
   where r.id = p_run_id and r.user_id = me and r.status = 'open'
   for update;
  if not found then
    raise exception 'arcade_run_invalid' using errcode = 'P0001';
  end if;
  secs := extract(epoch from now() - run.started_at);
  if secs > 7200 then
    raise exception 'arcade_run_invalid' using errcode = 'P0001', detail = 'void';   -- 열린 채로 남고 다음 시작 때 void
  end if;
  if not private.arcade_known(run.game) then                     -- 확인 함수가 없는 게임 (설정에서 빠진 게임 등)
    raise exception 'arcade_run_invalid' using errcode = 'P0001';
  end if;
  execute format('select private.%I($1, $2, $3, $4)', 'arcade_check_' || run.game)
    into why using p_score, p_counts, secs, cfg -> 'games' -> run.game;
  st := case when why is null then 'done' else 'rejected' end;

  update public.arcade_runs r
     set ended_at = now(), seconds = round(secs, 1), score = greatest(coalesce(p_score, 0), 0),
         counts = case when jsonb_typeof(p_counts) = 'object' and pg_column_size(p_counts) <= 2048 then p_counts end,
         gems = 0, week = cur, status = st, reason = why
   where r.id = run.id;

  select max(r.score) into best from public.arcade_runs r
   where r.user_id = me and r.game = run.game and r.week = cur and r.status = 'done';
  select x.rank into rk from private.arcade_ranked(run.game, cur) x where x.user_id = me;
  return jsonb_build_object('gems', 0, 'score', greatest(coalesce(p_score, 0), 0), 'best', best, 'rank', rk,
                            'cap_left', 0, 'status', st, 'runs_today', private.quest_arcade_today(me));
end
$$;

-- ---------------------------------------------------------------------------
-- 설정: 하루 상한 0
-- ---------------------------------------------------------------------------
update public.app_config c
   set value = (private.arcade_cfg() || '{"daily_cap": 0}'::jsonb)::text, updated_at = now()
 where c.key = 'arcade';

-- ---------------------------------------------------------------------------
-- 관리: 설정 바꾸기 (20261218 과 같고, gem_score·daily_cap 은 무시하고 daily_cap 0 을 지킴)
-- ---------------------------------------------------------------------------
create or replace function public.admin_arcade_config(p_config jsonb)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  cur jsonb;
  ck  text;
  gk  text;
  sk  text;
  s   record;
  v   numeric;
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  if p_config is null or jsonb_typeof(p_config) <> 'object' then
    raise exception 'arcade_config_invalid' using errcode = 'P0001';
  end if;
  perform 1 from public.app_config c where c.key = 'arcade' for update;   -- 두 관리자가 동시에 바꿀 때 하나씩
  cur := private.arcade_cfg();
  for ck in select jsonb_object_keys(p_config) loop
    if ck in ('gem_score', 'daily_cap') then                               -- 판 보석은 없앰: 예전 관리 창이 보내도 무시
      continue;
    end if;
    if ck = 'games' then
      if jsonb_typeof(p_config -> 'games') <> 'object' then
        raise exception 'arcade_config_invalid' using errcode = 'P0001';
      end if;
      for gk in select jsonb_object_keys(p_config -> 'games') loop
        if not private.arcade_known(gk) or jsonb_typeof(p_config -> 'games' -> gk) <> 'object' then
          raise exception 'arcade_config_invalid' using errcode = 'P0001';
        end if;
        for sk in select jsonb_object_keys(p_config -> 'games' -> gk) loop
          select * into s from private.arcade_game_spec() x where x.game = gk and x.k = sk;
          v := case when found then private.arcade_num(p_config -> 'games' -> gk -> sk, s.lo, s.hi, s.whole) end;
          if v is null then
            raise exception 'arcade_config_invalid' using errcode = 'P0001';
          end if;
          cur := jsonb_set(cur, array['games', gk, sk], to_jsonb(trim_scale(round(v, 2))));
        end loop;
      end loop;
    else
      select * into s from private.arcade_spec() x where x.k = ck;
      v := case when found then private.arcade_num(p_config -> ck, s.lo, s.hi, s.whole) end;
      if v is null then
        raise exception 'arcade_config_invalid' using errcode = 'P0001';
      end if;
      cur := cur || jsonb_build_object(ck, v);
    end if;
  end loop;
  cur := private.arcade_clean(cur) || '{"daily_cap": 0}'::jsonb;
  if (cur ->> 'weekly_bonus')::int < (cur ->> 'weekly_bonus_2')::int
     or (cur ->> 'weekly_bonus_2')::int < (cur ->> 'weekly_bonus_3')::int then   -- 1등 >= 2등 >= 3등
    raise exception 'arcade_config_invalid' using errcode = 'P0001';
  end if;
  if char_length(cur::text) > 4096 then                                    -- app_config 'arcade' 값 길이 한도
    raise exception 'arcade_config_invalid' using errcode = 'P0001';
  end if;
  insert into public.app_config (key, value, updated_at) values ('arcade', cur::text, now())
    on conflict (key) do update set value = excluded.value, updated_at = excluded.updated_at;
  perform private.admin_note('arcade_config', cur);
  return cur;
end
$$;
-- create or replace 한 함수는 실행 권한이 그대로 남음
