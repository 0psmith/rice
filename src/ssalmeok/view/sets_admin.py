"""쌀먹 - 콘텐츠 관리 창 '도전과제' 탭(ui/windows/content/sets.py)의 글자와 규칙 (Qt 없음, 이슈 #262).
설계: docs/plans/2026-12-17-세트-도전과제.md. 정한 아이템을 모으면 보상을 한 번 주는 세트 도전과제를 등록·수정·숨기기·삭제합니다.
편집 중인 초안은 {"id"(새로 만들면 None), "name", "need": [{"kind", "id"}], "count", "gems", "items": [{"kind", "id", "n"}], "hidden"}.
아이템 찾기는 이름이나 코드(id)의 일부로 하고, 이름은 지금 표(내장 + 서버 콘텐츠·펫)에서 읽습니다(view/mail.py 의 item_choices).
값 검사의 기준은 core/quest.py 의 clean_set 이고 서버(admin_save_set)가 다시 확인합니다."""
from ssalmeok.core.balance.quests import GEMS_RANGE, NAME_MAX, QUEST_ITEMS_MAX, SET_NEED_MAX, SETS_MAX
from ssalmeok.core.quest import clean_set
from ssalmeok.view import mail as M
from ssalmeok.view.quests import SET_KINDS, need_text, reward_text

KINDS = tuple(SET_KINDS)                                # 고를 수 있는 종류 (배경, 효과, 동물, 테두리)
ALL = "전체"
HINT = ("정한 아이템을 모으면 보상을 한 번 줘요. 저장하면 켜 있는 모든 쌀먹에 1분 안에 나타나요(예약 없음). "
        "이미 가진 아이템도 세고, 기간제는 세지 않아요. 같은 동물 여러 마리는 1개로 세요.")
EMPTY = "아직 만든 도전과제가 없어요. [새로 만들기]로 첫 도전과제를 만들어 보세요."
LOADING = "도전과제 목록을 불러오는 중이에요…"
LIST_FAILED = "도전과제 목록을 불러오지 못했어요."
SAVING, DELETING = "저장하는 중이에요…", "삭제하는 중이에요…"
NEW_TEXT, EDIT_TEXT, SAVE_TEXT, DELETE_TEXT = "새로 만들기", "고치기", "저장", "삭제"
HIDE_TEXT, SHOW_TEXT = "숨기기", "다시 보이기"
SAVE_DONE, HIDE_DONE, SHOW_DONE, DELETE_DONE = "저장했어요", "숨겼어요", "다시 보이게 했어요", "삭제했어요"
HIDDEN_BADGE = "숨김"
NAME_LABEL, NEED_LABEL, COUNT_LABEL, REWARD_LABEL = "이름", "모을 것", "필요 수", "보상"
FIND_HINT = "이름이나 코드로 찾기 (예: 무릉도원, taoyuan)"
NO_MATCH = "찾는 아이템이 없어요"
ADD, REMOVE = "더하기", "빼기"
DELETE_TITLE, DELETE_YES = "도전과제 삭제", "삭제"
CHANGE_TITLE, CHANGE_YES = "도전과제 바꾸기", "저장"


def new_draft():
    return {"id": None, "name": "", "need": [], "count": 1, "gems": 0, "items": [], "hidden": False}


def draft_of(row):
    """서버 줄 -> 초안 (새 dict)"""
    return {"id": row["id"], "name": row["name"], "need": [dict(it) for it in row["need"]], "count": row["count"],
            "gems": row["gems"], "items": [dict(it) for it in row["items"]], "hidden": bool(row.get("hidden"))}


def payload(draft):
    """초안 -> 서버로 보낼 값 (이름 앞뒤 공백 뺌, 숨김은 참일 때만)"""
    out = {k: draft[k] for k in ("need", "count", "gems", "items")}
    out["name"] = draft["name"].strip()
    if draft["hidden"]:
        out["hidden"] = True
    return out


def item_label(kind, iid, n=1):
    """'배경: 무릉도원(봄) (taoyuan_summer)', 여러 개면 '동물: 두루미 (crane) ×2'"""
    name = M.item_name(kind, iid)
    return f"{SET_KINDS.get(kind, kind)}: {name}" + (f" ({iid})" if name != iid else "") + (f" ×{n:,}" if n > 1 else "")


def _plain(s):
    return "".join((s or "").lower().split())


def find_items(query="", kind=None):
    """이름이나 코드에 query 가 들어간 아이템 [(kind, id, 보일 글)] (대소문자·띄어쓰기 무시, 빈 글이면 모두). kind: 한 종류만"""
    q = _plain(query)
    out = []
    for k in KINDS if kind is None else (kind,):
        for iid, name in M.item_choices(k):
            if q in _plain(name) or q in iid.lower():
                out.append((k, iid, f"{SET_KINDS[k]} · {name} · {iid}"))
    return out


def add_need(draft, kind, iid):
    """모을 것에 더함. 더했으면 True (이미 있거나 가득 찼으면 False). 필요 수가 '전부'였으면 같이 늘어남"""
    it = {"kind": kind, "id": iid}
    if it in draft["need"] or len(draft["need"]) >= SET_NEED_MAX:
        return False
    if draft["count"] >= len(draft["need"]):
        draft["count"] = len(draft["need"]) + 1
    draft["need"].append(it)
    return True


def remove_need(draft, i):
    if 0 <= i < len(draft["need"]):
        del draft["need"][i]
        draft["count"] = max(1, min(draft["count"], len(draft["need"])))


def add_reward(draft, kind, iid, n=1):
    """보상 물건에 더함 (같은 동물이면 수를 더함). 더했으면 True"""
    items = M.add_item(draft["items"], kind, iid, n)
    if len(items) > QUEST_ITEMS_MAX or items == draft["items"]:
        return False
    draft["items"] = items
    return True


def problems(draft):
    """초안의 문제 글 (없으면 빈 목록)"""
    out = []
    if not 1 <= len(draft["name"].strip()) <= NAME_MAX:
        out.append(f"이름은 1~{NAME_MAX}자로 써 주세요.")
    if not draft["need"]:
        out.append("모을 것을 하나 이상 골라 주세요.")
    if not draft["gems"] and not draft["items"]:
        out.append("보상을 정해 주세요 (보석이나 아이템).")
    if not GEMS_RANGE[0] <= draft["gems"] <= GEMS_RANGE[1]:
        out.append(f"보석은 {GEMS_RANGE[0]}~{GEMS_RANGE[1]:,}이에요.")
    if not out and clean_set(dict(payload(draft), id=draft["id"] or "set_1")) is None:
        out.append("값이 올바르지 않아요. 모을 것과 보상을 다시 확인해 주세요.")
    return out


def count_text(rows):
    hidden = sum(1 for r in rows if r.get("hidden"))
    return f"도전과제 {len(rows)} / {SETS_MAX}" + (f" (숨김 {hidden})" if hidden else "")


def can_add(rows):
    return len(rows) < SETS_MAX


def row_desc(row):
    """목록 한 줄의 설명: '모을 것: 배경 2 · 효과 2 · 동물 5 / 보상: 테두리: 무릉도원 / 받은 사람 3명'"""
    return (f"모을 것: {need_text(row['need'], row['count'])}\n보상: {reward_text(row['gems'], row['items'])}\n"
            f"받은 사람 {row.get('claimed', 0):,}명")


def delete_text(row):
    """삭제 확인 글"""
    got = row.get("claimed", 0)
    return (f"'{row['name']}' 도전과제를 삭제할까요?\n"
            + (f"이미 받은 {got:,}명의 보상은 그대로 남아요.\n" if got else "")
            + "다 모았지만 아직 [수령]하지 않은 사람은 더 이상 받을 수 없어요. 되돌릴 수 없으니, 잠시 닫는 것이면 [숨기기]를 쓰세요.")


def change_text(row):
    """받은 사람이 있는 세트를 고칠 때의 확인 글 (받은 사람이 없으면 '': 묻지 않음)"""
    got = row.get("claimed", 0) if row else 0
    return f"이미 {got:,}명이 받은 도전과제예요. 고쳐도 받은 사람은 다시 받을 수 없어요. 저장할까요?" if got else ""


def done_text(what, name):
    """'저장했어요: 무릉도원 모으기'"""
    return f"{what}: {name}"
