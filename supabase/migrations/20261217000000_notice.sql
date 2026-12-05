-- 서버 공지: 공지 창 맨 위의 글을 관리자가 관리 창(공지 탭)에서 고칩니다. 계획: docs/plans/2026-12-05-서버-공지.md
-- - notice 한 줄(id = 1): body(마크다운, 0 ~ 4000자. 빈 글이면 공지 없음), updated_at, updated_by.
-- - game_notice() -> {"text", "updated_at"} (누구나, 로그인 안 해도). 앱은 정책 번호가 바뀌었을 때 전체 받기에서 같이 받습니다.
-- - admin_set_notice(p_text) -> game_notice() 와 같은 모양 (관리자·주인만). 바로 바뀝니다 (예약 없음).
--   글이 실제로 바뀌면 정책 번호가 올라 켜 있는 앱이 1분 안에 받습니다.
-- - 오류 이름: not_admin, notice_invalid (null 이거나 4000자 넘음).

create table public.notice (
  id         int primary key default 1 check (id = 1),
  body       text not null default '',
  updated_at timestamptz not null default now(),
  updated_by uuid references auth.users (id) on delete set null,
  constraint notice_body_length check (char_length(body) <= 4000)
);
alter table public.notice enable row level security;
revoke all on public.notice from anon, authenticated;
grant select, insert, update on public.notice to service_role;

insert into public.notice (id, body) values (1,
  E'- 키보드를 많이 입력해서 작물을 키우고 코인을 얻으세요\n- 마우스 클릭 시 확률적으로 보석을 얻습니다');

create trigger policy_bump_upd after update on public.notice
  for each row when (old.body is distinct from new.body) execute function private.policy_bump();

-- 지금 공지 (누구나)
create function public.game_notice()
returns jsonb
language sql stable security definer set search_path = ''
as $$
  select jsonb_build_object('text', coalesce((select n.body from public.notice n where n.id = 1), ''),
                            'updated_at', (select n.updated_at from public.notice n where n.id = 1))
$$;

-- 공지 바꾸기 (관리자·주인). 끝의 빈 줄·공백은 지움. 같은 글이면 아무것도 바꾸지 않음 (정책 번호도 그대로).
create function public.admin_set_notice(p_text text)
returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare
  t text;
begin
  if not private.is_admin() then
    raise exception 'not_admin' using errcode = 'P0001';
  end if;
  if p_text is null then
    raise exception 'notice_invalid' using errcode = 'P0001';
  end if;
  t := rtrim(replace(p_text, E'\r\n', E'\n'), E' \t\n');
  if char_length(t) > 4000 then
    raise exception 'notice_invalid' using errcode = 'P0001',
          hint = '공지는 4000자까지 쓸 수 있어요.';
  end if;
  insert into public.notice (id, body, updated_at, updated_by) values (1, t, now(), auth.uid())
  on conflict (id) do update set body = excluded.body, updated_at = excluded.updated_at, updated_by = excluded.updated_by
    where public.notice.body is distinct from excluded.body;
  return public.game_notice();
end
$$;

revoke all on function public.game_notice(), public.admin_set_notice(text) from public, anon, authenticated;
grant execute on function public.game_notice() to anon, authenticated;
grant execute on function public.admin_set_notice(text) to authenticated;
