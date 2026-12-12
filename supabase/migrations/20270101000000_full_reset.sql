-- 관리자 전체 초기화 (이슈 #219, 결정 docs/adr/0007-전체-초기화.md). 프레스티지·시즌을 없애고, 정식 출시처럼 모두가
-- 처음부터 시작할 때 한 번 쓰는 관리자 기능 하나만 남깁니다.
--
-- 1. public.admin_full_reset(p_confirm text, p_min_version text) -> jsonb (관리자·주인만, 한 트랜잭션):
--    - 확인 문구 p_confirm 이 '전체 초기화' 그대로여야 함 (앞뒤 빈칸은 뺌, 아니면 reset_confirm_mismatch).
--      p_min_version 은 버전 모양이어야 함 (아니면 version_invalid). 관리자가 아니면 not_admin.
--    - 초기화 번호(예전 이름 '시즌', public.seasons) 를 하나 올림: 이름 '초기화 N'. seasons 에 넣으면 정책 번호가 오름
--      (20261214000000_policy.sql 의 policy_bump), 앱은 1분 안에 새 번호를 앎.
--    - 지난 기록 보관: season_archive 에 지난 번호의 모든 saves 를 넣음 (예전 admin_start_season 과 같음, 순위 자리 포함).
--    - saves: 모든 행을 새 농장으로 바꿈. farm = {"season": 새 번호} (앱의 clean_farm·웹 cleanFarm 이 새 농장으로 읽음),
--      total 0, level 1, season 새 번호, absorbed·absorbed_gems 빈 칸, device_id·device_name 없음(주 기기 없음: 다음에 켜는
--      기기가 받아서 주 기기가 됨), updated_at 지금. 행을 지우지 않는 까닭: 앱의 '새 계정 첫 올리기'(서버 기록 없음 -> 이 컴퓨터
--      기록을 번호만 바꿔 올림) 규칙이 지난 기록을 그대로 다시 올리지 않게.
--      이 바꾸기 동안만 saves 의 사용자 트리거(saves_touch, saves_version_guard, saves_min_version, saves_season_guard,
--      saves_to_stats, saves_to_daily)를 끔 (DISABLE TRIGGER USER, 트랜잭션 안의 DDL 이라 오류가 나면 같이 되돌아감).
--      순위 요약은 아래에서 지우고, 줄어든 total 을 매크로 의심·하루 칸으로 셀 일도 없게.
--    - 지움: press_inbox(같이 치기 우편함), stats·stats_daily(순위 요약·기간 순위: 새로 올리면 새 계정처럼 다시 생김),
--      quest_grants·quest_daily_claims·quest_ach(퀘스트 받은 기록), showcase(대표), arcade_runs·arcade_daily·
--      arcade_weeks(주간 정산·podium)·arcade_inbox(오락실 판·순위·보상 우편), mail(운영 우편 전부, mail_box·mail_welcome 은
--      cascade 로 같이).
--    - 남김: auth 계정, profiles(닉네임·권한·공개 순위), friendships, game_log(관리용 플레이 기록), devices, admin_log,
--      정책·배율·콘텐츠·펫·공지·앱 설정.
--    - 환영 우편(달팽이, 20261226000000_welcome_mail.sql)을 새로 한 통 만들어 private.mail_welcome 에 넣고 지금 프로필이 있는
--      모든 계정에 넣음. 지운 환영 우편이 있으면 그 제목·내용·물건을 그대로 씀. mail_welcome 은 우편이 지워질 때 같이
--      지워지므로 초기화마다 새 우편 한 통이 되고, '한 계정에 한 번'(mail_box 의 (user_id, mail_id) 키)이 초기화 번호마다
--      한 번이 됨. 그 뒤 새로 만든 프로필은 예전 트리거 profiles_welcome_mail 이 그대로 넣음 (함수는 바꾸지 않음).
--    - 최소 버전(app_config 'min_app_version')을 p_min_version 으로 올림 (낮추지 않음): 이 기능을 모르는 예전 앱이 지난 농장을
--      다시 올리지 못하게. 관리 창은 지금 앱 VERSION 을 보냄.
--    - admin_log 에 'full_reset' 을 남기고 {"season", "archived", "saves", "welcome"} 을 돌려줌.
-- 2. public.admin_start_season(text, text, text) 를 지움: 성장만 초기화하는 시즌은 없앴습니다. (이 함수를 부르던 예전 관리 창은
--    함수를 찾지 못한다는 오류를 보임.) seasons·season_archive 표, current_season(), saves.season, saves_season_guard 는
--    초기화 번호로 그대로 씀.
-- 3. private.saves_season_guard 를 다시 만듦 (20261211000000_admin.sql 의 것을 대신함): 거절 안내(hint) 글만 '초기화' 로.
-- 예전 앱을 위해 그대로 두는 것: leaderboard·period_leaderboard 의 prestige 열과 'season' 기간, friend_farm 의 'prestige' 칸
-- (20261231000002_prestige.sql). 초기화한 농장에는 prestige 가 없어 늘 0 입니다.

-- ---------------------------------------------------------------------------
-- 1. 관리자 전체 초기화
-- ---------------------------------------------------------------------------
create function public.admin_full_reset(p_confirm text, p_min_version text)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  old_id   int;
  new_id   int;
  cur_v    text;
  n_arch   int;
  n_saves  int;
  n_wel    int;
  w_title  text := '달팽이 선물';
  w_body   text := E'쌀먹에 오신 것을 환영해요!\n새 기본 동물 달팽이를 한 마리 보내 드려요.';
  w_items  jsonb := '[{"kind": "animal", "id": "snail", "n": 1}]'::jsonb;
  mid      bigint;
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  if btrim(coalesce(p_confirm, '')) <> '전체 초기화' then
    raise exception 'reset_confirm_mismatch' using errcode = 'P0001';
  end if;
  if private.version_parts(p_min_version) is null then
    raise exception 'version_invalid' using errcode = 'P0001';
  end if;
  lock table public.seasons in exclusive mode;
  old_id := private.season_now();
  new_id := old_id + 1;

  -- 지난 기록 보관 (전체 순위 자리 포함, 예전 admin_start_season 과 같음)
  insert into public.season_archive (season, user_id, nickname, total, level, animal_count, flagged, rank, farm)
  select old_id, s.user_id, st.nickname, s.total, s.level, st.animal_count, st.flagged,
         rank() over (order by coalesce(st.flagged, false), s.level desc, s.total desc),
         s.farm
    from public.saves s left join public.stats st using (user_id)
  on conflict (season, user_id) do nothing;
  get diagnostics n_arch = row_count;

  insert into public.seasons (id, name, started_by) values (new_id, '초기화 ' || new_id, auth.uid());

  -- 서버 기록을 모두 새 농장으로 (트리거는 이 동안만 끔)
  alter table public.saves disable trigger user;
  update public.saves
     set farm = jsonb_build_object('season', new_id), total = 0, level = 1, season = new_id,
         absorbed = '{}'::jsonb, absorbed_gems = '{}'::jsonb, device_id = null, device_name = null, updated_at = now();
  get diagnostics n_saves = row_count;
  alter table public.saves enable trigger user;

  -- 같이 치기 우편함, 순위 요약·기간 순위, 퀘스트, 대표, 오락실
  delete from public.press_inbox;
  delete from public.stats_daily;
  delete from public.stats;
  delete from public.quest_daily_claims;
  delete from public.quest_ach;
  delete from public.quest_grants;
  delete from public.showcase;
  delete from public.arcade_inbox;
  delete from public.arcade_weeks;
  delete from public.arcade_daily;
  delete from public.arcade_runs;

  -- 우편 전부 (mail_box·mail_welcome 은 cascade). 지울 환영 우편의 모양은 먼저 읽어 둠
  select m.title, m.body, m.items into w_title, w_body, w_items
    from private.mail_welcome x join public.mail m on m.id = x.mail_id
   order by m.id desc limit 1;
  if not found then
    w_title := '달팽이 선물';
    w_body := E'쌀먹에 오신 것을 환영해요!\n새 기본 동물 달팽이를 한 마리 보내 드려요.';
    w_items := '[{"kind": "animal", "id": "snail", "n": 1}]'::jsonb;
  end if;
  delete from public.mail;

  -- 환영 우편 새로 한 통 + 지금 프로필이 있는 모든 계정에게 (관리자 전체 우편과 같은 fan-out)
  insert into public.mail (title, body, items, to_all, created_by)
    values (w_title, w_body, w_items, true, null)
    returning id into mid;
  insert into private.mail_welcome (mail_id) values (mid);
  insert into public.mail_box (mail_id, user_id)
    select mid, p.user_id from public.profiles p
    on conflict do nothing;
  get diagnostics n_wel = row_count;
  update public.mail set recipients = n_wel where id = mid;

  -- 최소 버전: 예전 앱이 지난 농장을 다시 올리지 못하게 (낮추지는 않음)
  select c.value into cur_v from public.app_config c where c.key = 'min_app_version';
  if cur_v is null or private.version_parts(cur_v) is null
     or private.version_parts(p_min_version) > private.version_parts(cur_v) then
    insert into public.app_config (key, value, updated_at) values ('min_app_version', btrim(p_min_version), now())
      on conflict (key) do update set value = excluded.value, updated_at = excluded.updated_at;
  end if;

  perform private.admin_note('full_reset', jsonb_build_object('season', new_id, 'archived', n_arch, 'saves', n_saves,
                                                              'welcome', n_wel, 'min_version', btrim(p_min_version)));
  return jsonb_build_object('season', new_id, 'archived', n_arch, 'saves', n_saves, 'welcome', n_wel);
end
$$;

revoke all on function public.admin_full_reset(text, text) from public, anon, authenticated;
grant execute on function public.admin_full_reset(text, text) to authenticated;

-- ---------------------------------------------------------------------------
-- 2. 예전 새 시즌 시작 없애기
-- ---------------------------------------------------------------------------
drop function public.admin_start_season(text, text, text);

-- ---------------------------------------------------------------------------
-- 3. 저장 막기: 20261211000000_admin.sql 그대로에 안내 글만 '초기화'
-- ---------------------------------------------------------------------------
create or replace function private.saves_season_guard()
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
          hint = '관리자가 기록을 초기화했어요. 앱이 농장을 새 농장으로 바꾼 뒤 다시 올립니다.';
  end if;
  if new.season > cur then
    raise exception 'season_invalid' using errcode = 'P0001', detail = cur::text;
  end if;
  return new;
end
$$;

revoke all on function private.saves_season_guard() from public, anon, authenticated;
