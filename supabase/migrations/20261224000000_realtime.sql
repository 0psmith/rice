-- 실시간 알림(초인종) 서버 쪽. 결정: docs/adr/0006-실시간-연결.md (이슈 #72 1단계)
-- 실시간 연결은 '바뀌었다'는 알림만 보냅니다. 앱은 알림을 받으면 지금처럼 REST 로 다시 읽습니다. 표의 읽기 권한은 넓히지 않습니다.
--
-- 1) postgres_changes: saves, press_inbox 를 supabase_realtime publication 에 넣습니다.
--    두 표 모두 이미 authenticated 의 select 권한과 '본인 것만 읽기' 정책이 있어(20261204000000_init.sql,
--    20261206000000_press_inbox.sql), Realtime 은 그 RLS 로 본인 줄의 바뀜만 보냅니다. anon 은 select 권한이 없어 받지 못합니다.
--    replica identity 는 기본(키만) 그대로: 알림만 쓰므로 UPDATE/DELETE 의 예전 값 전체가 필요 없습니다.
-- 2) 비공개 채널 권한 (realtime.messages 의 RLS, private 채널에 들어갈 때·받을 때 Realtime 이 봄):
--    - 'user:<내 id>': 로그인한 본인만 받음. 앱이 보낼 수 있는 것은 Presence(내 기기 알리기)뿐이고 Broadcast 는 못 보냄
--      (이 채널의 Broadcast 는 아래 서버 트리거만 보냄. 그래서 남이 가짜 초인종을 누를 수 없음).
--    - 'policy': 누구나(로그인 안 해도) 받기만. 보내는 것은 서버 트리거뿐.
-- 3) Broadcast 초인종 (표를 열지 않고 알림만 보냄, realtime.send):
--    - policy_head_state 의 번호가 바뀌면 'policy' 채널에 event 'policy' {version}. 이 표는 anon·authenticated 가 읽을 수 없어
--      postgres_changes 대신 이 방법을 씁니다 (앱은 알림을 받으면 policy_head() 로 다시 물음).
--    - 우편이 생기면 'user:<받는 사람>' 채널에 event 'mail': 오락실 주간 보상(arcade_inbox) {kind: 'arcade'},
--      운영 우편(mail_box, 20261222000000_mail.sql) {kind: 'ops'}. 두 표 모두 사용자가 직접 읽을 수 없습니다
--      (arcade_mailbox·mail_inbox RPC 로만). Realtime 만을 위해 mail_box 에 본인 읽기 정책을 더하지 않습니다:
--      REST 로도 열리고(받은 시각까지 보임), 알림에는 '왔다'만 있으면 되기 때문입니다.
--      '전체'에게 보내면 계정 수만큼 알림이 나갑니다 (한 통에 계정 수 + 켜 둔 앱 수만큼 메시지, ADR 0006 "요금제 상한").
--    - 알림을 보내지 못해도(Realtime 이 없는 로컬 DB 등) 원래 일은 그대로 되게 오류를 삼킵니다. 앱은 주기 조회로도 받습니다.
-- 공개(public) 채널은 쓰지 않습니다. 대시보드 Realtime 설정의 'Allow public access' 를 끄면 공개 키로 아무 채널에나 Broadcast 를
-- 보내 메시지 한도를 쓰는 일을 막을 수 있습니다 (ADR 0006 "보안").

-- ---------------------------------------------------------------------------
-- 1. postgres_changes
-- ---------------------------------------------------------------------------
alter publication supabase_realtime add table public.saves, public.press_inbox;

-- ---------------------------------------------------------------------------
-- 2. 비공개 채널 권한
-- ---------------------------------------------------------------------------
create policy "realtime: 내 채널 받기" on realtime.messages
  for select to authenticated
  using ((select realtime.topic()) = 'user:' || (select auth.uid())::text);

create policy "realtime: 내 채널에 Presence 알리기" on realtime.messages
  for insert to authenticated
  with check ((select realtime.topic()) = 'user:' || (select auth.uid())::text and extension = 'presence');

create policy "realtime: 정책 채널 받기" on realtime.messages
  for select to anon, authenticated
  using ((select realtime.topic()) = 'policy' and extension = 'broadcast');

-- ---------------------------------------------------------------------------
-- 3. Broadcast 초인종
-- ---------------------------------------------------------------------------
create function private.ring_policy()
returns trigger
language plpgsql security definer set search_path = ''
as $$
begin
  begin
    perform realtime.send(jsonb_build_object('version', new.version), 'policy', 'policy', true);
  exception when others then
    null;                               -- 알림을 못 보내도 정책 번호는 바뀌어야 함
  end;
  return null;
end
$$;

create trigger policy_head_ring after update on public.policy_head_state
  for each row when (old.version is distinct from new.version) execute function private.ring_policy();

create function private.ring_arcade_mail()
returns trigger
language plpgsql security definer set search_path = ''
as $$
begin
  begin
    perform realtime.send(jsonb_build_object('kind', 'arcade'), 'mail', 'user:' || new.user_id::text, true);
  exception when others then
    null;                               -- 알림을 못 보내도 우편은 들어가야 함
  end;
  return null;
end
$$;

create trigger arcade_inbox_ring after insert on public.arcade_inbox
  for each row execute function private.ring_arcade_mail();

create function private.ring_ops_mail()
returns trigger
language plpgsql security definer set search_path = ''
as $$
begin
  begin
    perform realtime.send(jsonb_build_object('kind', 'ops'), 'mail', 'user:' || new.user_id::text, true);
  exception when others then
    null;                               -- 알림을 못 보내도 우편은 들어가야 함
  end;
  return null;
end
$$;

create trigger mail_box_ring after insert on public.mail_box
  for each row execute function private.ring_ops_mail();

revoke all on function private.ring_policy(), private.ring_arcade_mail(), private.ring_ops_mail()
  from public, anon, authenticated;
