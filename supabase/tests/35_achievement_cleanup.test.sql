-- 도전과제 목록 정리 (20270101000050_achievement_cleanup.sql, 이슈 #256): 기본 설정의 순서·이름·보상·숨김
begin;
create extension if not exists pgtap with schema extensions;
select plan(7);

select is((select array_agg(e ->> 'id' order by i) from jsonb_array_elements(private.quest_default() -> 'achievements') with ordinality t(e, i)),
          array['keys_reach', 'animal_screen', 'animal_taskbar', 'friend_first', 'friend_visit', 'showcase_animal', 'showcase_crop',
                'frame_set', 'animals', 'crops', 'backgrounds', 'effects', 'keys', 'auto', 'basket', 'basket_full', 'crop_max',
                'level', 'crop_levels'],
          '도전과제 순서');
select is((select array_agg(e ->> 'id' order by e ->> 'id') from jsonb_array_elements(private.quest_default() -> 'achievements') e
            where (e ->> 'hidden')::boolean), array['crop_levels', 'level'], '레벨 달성·작물 레벨업은 숨김');
select is((select e - 'id' - 'type' from jsonb_array_elements(private.quest_default() -> 'achievements') e where e ->> 'id' = 'crops'),
          '{"name": "작물 모으기", "step": 1, "gems": 10}'::jsonb, '작물 모으기: 1종마다 보석 10');
select is((select (e ->> 'gems')::int from jsonb_array_elements(private.quest_default() -> 'achievements') e where e ->> 'id' = 'basket_full'),
          20, '바구니를 꽉 채워 봤음: 보석 20');
select is((select e ->> 'name' from jsonb_array_elements(private.quest_default() -> 'achievements') e where e ->> 'id' = 'friend_first'),
          '처음으로 친구 등록해보기', '친구 과제 이름');
select is(private.quest_clean(private.quest_default()) -> 'achievements', private.quest_default() -> 'achievements',
          '기본 설정은 정리해도 그대로 (숨김 줄 포함)');
select is(array[private.ach_progress('{"crops": [{"id": "데이지"}]}', 1, 'crops'),
                private.ach_progress('{"crops": [{"id": "데이지"}, {"id": "쌀"}, {"id": "보리"}]}', 1, 'crops'),
                private.ach_progress('{"crops": []}', 1, 'crops')], array[0, 2, 0]::bigint[],
          '작물 모으기 진행도는 처음 작물을 빼고 셈');

select * from finish();
rollback;
