-- 도전과제 목록 정리 (이슈 #256): 순서·이름·보상을 고치고 레벨 달성·작물 레벨업을 숨깁니다.
-- 앞 정의는 20270101000040_quest_items.sql 의 private.quest_default(). 앱 core/balance/quests.py 의 DEFAULT_QUESTS 와 같고
-- tests/test_server_rules.py 가 확인합니다.
--
-- 1. 기본 설정(private.quest_default)의 도전과제 줄을 새 순서·값으로 바꿉니다.
--    - 이름: 동물/작물/배경/효과 모음 -> 모으기, 타자치기 -> 타자 치기, 만렙 찍은 작물 개수 -> 작물 만렙까지 키우기,
--      처음으로 친구 등록하기 -> 처음으로 친구 등록해보기
--    - 보상: 작물 모으기 10종마다 보석 10 -> 1종마다 보석 10 (step 10 -> 1), 바구니를 꽉 채워 봤음 보석 30 -> 20
--    - 레벨 달성(level)·작물 레벨업(crop_levels)은 받은 기록(quest_ach_claims 등)이 id 를 가리켜 지우지 않고 hidden
-- 2. 이미 저장된 설정(app_config 'quests')의 도전과제도 같은 순서·값으로 바꿉니다. 저장된 줄의 보상 물건(items)은 그대로 두고,
--    기본 설정에 없는 id 의 줄은 끝에 그대로 남깁니다. 일일·주간은 건드리지 않습니다. 정책 번호가 올라 켜 있는 앱이 받습니다.
--
-- 받은 데까지의 기록(upto)은 단계가 아니라 진행도로 남으므로, 작물 모으기 간격을 줄여도 이미 받은 진행도까지를 다시 주지는 않습니다
-- (예: 10종에서 1단계를 받았으면 11종째부터 1종마다 받음).

create or replace function private.quest_default()
returns jsonb
language sql immutable set search_path = ''
as $$
  select $q${
  "v": 1,
  "daily": [
    {"id": "login", "type": "login", "name": "로그인하기", "target": 1, "gems": 1},
    {"id": "gacha", "type": "gacha", "name": "뽑기 1회 하기", "target": 1, "gems": 5},
    {"id": "keys1", "type": "keys", "name": "타자치기 (1)", "target": 10000, "gems": 10},
    {"id": "keys2", "type": "keys", "name": "타자치기 (2)", "target": 20000, "gems": 10},
    {"id": "keys3", "type": "keys", "name": "타자치기 (3)", "target": 30000, "gems": 10},
    {"id": "arcade", "type": "arcade", "name": "오락실 3회 완료", "target": 3, "gems": 30},
    {"id": "harvest", "type": "harvest", "name": "작물 1번 수확하기", "target": 1, "gems": 5},
    {"id": "sell", "type": "sell", "name": "바구니 판매 1회 하기", "target": 1, "gems": 5}
  ],
  "weekly": [],
  "achievements": [
    {"id": "keys_reach", "type": "keys_reach", "name": "타자 950,914회 달성", "step": 950914, "gems": 0, "max": 1, "items": [{"kind": "animal", "id": "flying_squirrel", "n": 1}]},
    {"id": "animal_screen", "type": "animal_screen", "name": "화면 안 동물 등록해보기", "step": 1, "gems": 5, "max": 1},
    {"id": "animal_taskbar", "type": "animal_taskbar", "name": "작업표시줄 동물 등록해보기", "step": 1, "gems": 5, "max": 1},
    {"id": "friend_first", "type": "friend_first", "name": "처음으로 친구 등록해보기", "step": 1, "gems": 5, "max": 1},
    {"id": "friend_visit", "type": "friend_visit", "name": "친구농장 구경해보기", "step": 1, "gems": 5, "max": 1},
    {"id": "showcase_animal", "type": "showcase_animal", "name": "대표동물 등록해보기", "step": 1, "gems": 5, "max": 1},
    {"id": "showcase_crop", "type": "showcase_crop", "name": "대표작물 등록해보기", "step": 1, "gems": 5, "max": 1},
    {"id": "frame_set", "type": "frame_set", "name": "테두리 적용해보기", "step": 1, "gems": 5, "max": 1},
    {"id": "animals", "type": "animals", "name": "동물 모으기", "step": 10, "gems": 5},
    {"id": "crops", "type": "crops", "name": "작물 모으기", "step": 1, "gems": 10},
    {"id": "backgrounds", "type": "backgrounds", "name": "배경 모으기", "step": 5, "gems": 5},
    {"id": "effects", "type": "effects", "name": "효과 모으기", "step": 5, "gems": 5},
    {"id": "keys", "type": "keys", "name": "타자 치기", "step": 100000, "gems": 30},
    {"id": "auto", "type": "auto", "name": "자동 수확을 구매함", "step": 1, "gems": 20, "max": 1},
    {"id": "basket", "type": "basket", "name": "바구니 확장", "step": 1, "gems": 10},
    {"id": "basket_full", "type": "basket_full", "name": "바구니를 꽉 채워 봤음", "step": 1, "gems": 20, "max": 1},
    {"id": "crop_max", "type": "crop_max", "name": "작물 만렙까지 키우기", "step": 1, "gems": 10},
    {"id": "level", "type": "level", "name": "레벨 달성", "step": 10, "gems": 10, "hidden": true},
    {"id": "crop_levels", "type": "crop_levels", "name": "작물 레벨업", "step": 1, "gems": 2, "hidden": true}
  ]
}$q$::jsonb
$$;

do $$
declare
  v    jsonb;
  ach  jsonb;
begin
  begin
    select c.value::jsonb into v from public.app_config c where c.key = 'quests';
  exception when others then
    v := null;
  end;
  if v is null or jsonb_typeof(v) <> 'object' or jsonb_typeof(v -> 'achievements') is distinct from 'array' then
    return;                                                 -- 없거나 깨짐: 서버가 새 기본값을 씀
  end if;
  -- 기본 설정 순서대로 (저장된 줄에 물건이 있으면 그 물건), 그 뒤에 기본 설정에 없는 저장된 줄
  select coalesce(jsonb_agg(x.e order by x.k, x.i), '[]'::jsonb) into ach
    from (
      select d.i, 0 as k,
             case when jsonb_typeof(o.e -> 'items') = 'array' then d.e || jsonb_build_object('items', o.e -> 'items')
                  else d.e end as e
        from jsonb_array_elements(private.quest_default() -> 'achievements') with ordinality d(e, i)
        left join lateral (select s.e from jsonb_array_elements(v -> 'achievements') s(e)
                            where s.e ->> 'id' = d.e ->> 'id' limit 1) o on true
      union all
      select s.i, 1 as k, s.e
        from jsonb_array_elements(v -> 'achievements') with ordinality s(e, i)
       where not exists (select 1 from jsonb_array_elements(private.quest_default() -> 'achievements') d(e)
                          where d.e ->> 'id' = s.e ->> 'id')
    ) x;
  v := jsonb_set(v, '{achievements}', ach);
  if char_length(v::text) > 8192 then                       -- app_config 'quests' 값 길이 한도
    raise exception 'quests config too long: %', char_length(v::text);
  end if;
  update public.app_config c set value = v::text, updated_at = now() where c.key = 'quests';
end
$$;
