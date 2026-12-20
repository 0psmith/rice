-- 펫 출력 크기 (이슈 #287): pets 에 size 칸(기본 화면 동물 줄·작업표시줄에서 걷는 그림 높이 px)을 더함.
-- 값은 64 / 96 / 128 만, 기본 64 (지금까지와 같은 크기). 앱 규칙은 core/animals.py 의 PET_SIZES·clean_size.
--
-- 예전 앱과 함께 돌아야 함:
-- - 예전 앱은 pets 를 열 이름을 적어 읽으므로(net/pets.py 의 COLUMNS) 이 칸을 보지 않고, 모든 펫을 64 로 그립니다.
-- - 예전 앱이 펫을 만들면(insert 에 size 없음) 기본 64, 고치면(PATCH 에 size 없음) 그 칸은 그대로입니다.
-- - 새 앱은 이 칸이 없는 서버면 예전 열로 다시 읽습니다 (먼저 앱을 게시해도 펫을 못 받는 일은 없음).
-- 있는 행은 모두 64 가 되고, 칸을 더하는 것만으로는 rev·정책 번호가 오르지 않습니다 (행 트리거가 돌지 않음).

alter table public.pets
  add column size int not null default 64
  constraint pets_size_check check (size in (64, 96, 128));

-- pets 는 열마다 쓰기 권한을 줌 (20261204000000_init.sql). 읽기는 표 전체라 새 칸도 그대로 읽힘
grant insert (size) on public.pets to authenticated;
grant update (size) on public.pets to authenticated;

-- 크기만 바꿔도 rev 가 오르게 (그래야 정책 번호가 올라 켜 있는 앱이 다시 받음: 20261214000000_policy.sql 의 policy_bump_upd).
-- 나머지는 20261204000000_init.sql 의 것과 같음.
create or replace function private.pets_before_write()
returns trigger
language plpgsql set search_path = ''
as $$
declare
  e record;
begin
  if tg_op = 'UPDATE' and new.id is distinct from old.id then
    raise exception 'pet_id_immutable' using errcode = 'P0001';
  end if;
  if jsonb_typeof(new.motions) <> 'object' then
    raise exception 'pet_invalid' using errcode = 'P0001';
  end if;
  for e in select * from jsonb_each(new.motions) loop
    if e.key not in ('walk', 'idle', 'rest', 'sheet')
       or jsonb_typeof(e.value) <> 'object'
       or jsonb_typeof(e.value -> 'path') is distinct from 'string'
       or not private.pet_path_ok(e.value ->> 'path')
       or split_part(e.value ->> 'path', '/', 1) <> new.id then
      raise exception 'pet_invalid' using errcode = 'P0001';
    end if;
  end loop;
  if tg_op = 'INSERT' then
    new.rev := 1;
    new.updated_at := now();
  elsif (new.name, new.weight, new.status, new.fps, new.motions, new.size)
        is distinct from (old.name, old.weight, old.status, old.fps, old.motions, old.size) then
    new.rev := old.rev + 1;
    new.updated_at := now();
  else
    new.rev := old.rev;
    new.updated_at := old.updated_at;
  end if;
  return new;
end
$$;
