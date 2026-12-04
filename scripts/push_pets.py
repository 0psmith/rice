"""내장 펫(resources/animals + animals.json)을 서버(Supabase pets 표와 pets 버킷)에 처음 한 번 올립니다. 2.4부터 펫은 서버가 기준입니다.
앱 주인(owner)·관리자(admin)·펫 담당(pet_admin) 계정으로 로그인해야 올릴 수 있습니다. 서버의 RLS 도 같은 권한을 다시 확인합니다.

사용법 (프로젝트 폴더에서):
  uv run python scripts/push_pets.py                 # 미리 보기만 (기본, 로그인 없음): 무엇을 올릴지 보여 줌
  uv run python scripts/push_pets.py --apply         # 브라우저로 로그인한 뒤 올림
  uv run python scripts/push_pets.py --apply --provider kakao
  uv run python scripts/push_pets.py --apply --overwrite    # 서버에 이미 있고 내용이 다른 펫도 내장 펫으로 덮어씀

- 펫마다 모션 GIF(<id>/<id>_<모션>_<가로>px.gif)와 시트 그림(<id>/<id>_sheet.png, 있으면)을 올리고 pets 행을 씁니다(upsert).
  이름·가중치는 animals.json, 시트의 frames / fps 도 animals.json 에서 가져옵니다.
- 여러 번 돌려도 됩니다: 서버 행의 그림 지문(sha)이 같은 파일은 다시 올리지 않고, 내용이 같은 펫은 건너뜁니다.
- 서버에 이미 있고 내용이 다른 펫(펫 관리 창에서 고친 펫 등)은 --overwrite 가 없으면 건드리지 않습니다. 숨김 상태는 늘 그대로 둡니다.
- 다른 Supabase 프로젝트에 시험하려면 환경 변수 SSALMEOK_SUPABASE_URL / SSALMEOK_SUPABASE_KEY 를 정합니다."""
import argparse
import os
import re
import sys
import webbrowser

from ssalmeok.core.animals import ANIMAL_DIR, load_animals
from ssalmeok.core.petfiles import MOTIONS, PetError, gif_info_bytes, motion_files
from ssalmeok.net import config
from ssalmeok.net.pet_store import (CACHE_SECONDS, MAX_ID, MAX_NAME, MAX_WEIGHT, check_upload, motion_entry, pet_error,
                                    seed_row, sheet_entry)
from ssalmeok.net.pets import BUCKET, MAX_GIF_BYTES, TABLE
from ssalmeok.paths import resource_path

ADMIN_ROLES = ("pet_admin", "admin", "owner")
SERVER_ID_RE = re.compile(r"^[a-z0-9_]{1,%d}$" % MAX_ID)


# ---------- 내장 펫 읽기 (순수에 가깝게: 파일만 읽음) ----------
def _read(path):
    with open(path, "rb") as f:
        return f.read()


def sheet_file(root, aid):
    """게임이 쓰는 시트 그림 (<id>/<id>_sheet.png 또는 <id>_sheet.png). 없으면 None"""
    for path in (os.path.join(root, aid, f"{aid}_sheet.png"), os.path.join(root, f"{aid}_sheet.png")):
        if os.path.isfile(path):
            return path
    return None


def collect_local(root, json_file=None):
    """올릴 내장 펫 목록. [{"id", "name", "weight", "motions": {칸: 값}, "uploads": [(버킷 경로, 내용, content-type)],
    "problem": 올릴 수 없는 이유 또는 ""}] (animals.json 순서)"""
    out = []
    for a in load_animals(json_file or os.path.join(root, "animals.json")):
        aid, name, weight = a["id"], a["name"], a["weight"]
        weight = int(weight) if float(weight).is_integer() else weight
        pet = {"id": aid, "name": name, "weight": weight, "motions": {}, "uploads": [], "problem": ""}
        out.append(pet)
        if not SERVER_ID_RE.match(aid):
            pet["problem"] = f"코드값이 서버 규칙(영문 소문자·숫자·_ {MAX_ID}자까지)에 맞지 않아요"
            continue
        if len(name) > MAX_NAME or weight > MAX_WEIGHT:
            pet["problem"] = "이름이 너무 길거나 가중치가 너무 커요"
            continue
        try:
            for m in MOTIONS:
                files = motion_files(os.path.join(root, aid), aid, m)
                if not files:
                    continue
                data = _read(files[0])
                info = gif_info_bytes(data)
                check_upload(m, data, info)
                path, entry, ctype = motion_entry(aid, m, data, info)
                pet["motions"][m] = entry
                pet["uploads"].append((path, data, ctype))
            sheet = sheet_file(root, aid)
            if sheet:
                data = _read(sheet)
                if len(data) > MAX_GIF_BYTES:
                    raise PetError("시트 그림이 너무 커요 (2MB 까지)")
                path, entry, ctype = sheet_entry(aid, data, a.get("frames"), a.get("fps"))
                pet["motions"]["sheet"] = entry
                pet["uploads"].append((path, data, ctype))
        except (PetError, OSError) as e:
            pet["problem"] = str(e) or e.__class__.__name__
            continue
        if "sheet" not in pet["motions"] and not ({"walk", "idle"} & set(pet["motions"])):
            pet["problem"] = "그림이 없어요 (걷기나 멈춤 GIF, 또는 시트가 필요해요)"
    return out


# ---------- 계획 (순수) ----------
def _same_value(a, b):
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return a == b


def plan_push(local, server_rows, overwrite=False):
    """무엇을 할지 정합니다. [{"id", "action", "uploads": [버킷 경로...], "row": pets 행 또는 None, "why": 설명}]
    action: "new"(서버에 없음) / "update"(다르고 overwrite) / "same"(같음, 건너뜀) / "differs"(다르지만 overwrite 아님, 건너뜀)
            / "skip"(올릴 수 없음)"""
    server = {r.get("id"): r for r in server_rows or [] if isinstance(r, dict)}
    plan = []
    for pet in local:
        aid = pet["id"]
        if pet["problem"]:
            plan.append({"id": aid, "action": "skip", "uploads": [], "row": None, "why": pet["problem"]})
            continue
        cur = server.get(aid)
        cur_motions = cur.get("motions") if cur and isinstance(cur.get("motions"), dict) else {}
        uploads = []
        for path, _data, _ctype in pet["uploads"]:
            kind = next(k for k, e in pet["motions"].items() if e["path"] == path)
            old = cur_motions.get(kind) if isinstance(cur_motions.get(kind), dict) else {}
            if not (old.get("path") == path and old.get("sha") == pet["motions"][kind]["sha"]):
                uploads.append(path)
        row = seed_row(aid, pet["name"], pet["weight"], pet["motions"])
        if cur is None:
            plan.append({"id": aid, "action": "new", "uploads": uploads, "row": row, "why": "서버에 없음"})
            continue
        same = (cur.get("name") == pet["name"] and _same_value(cur.get("weight"), pet["weight"])
                and cur_motions == pet["motions"])
        if same and not uploads:
            plan.append({"id": aid, "action": "same", "uploads": [], "row": None, "why": "서버와 같음"})
        elif overwrite:
            plan.append({"id": aid, "action": "update", "uploads": uploads, "row": row, "why": "서버와 다름 (덮어씀)"})
        else:
            plan.append({"id": aid, "action": "differs", "uploads": [], "row": None,
                         "why": "서버와 다름 (--overwrite 가 없어 그대로 둠)"})
    return plan


def summary(plan):
    """미리 보기 글 (줄 목록)"""
    names = {"new": "새로 올림", "update": "덮어씀", "same": "같음", "differs": "다름(그대로)", "skip": "올릴 수 없음"}
    lines = []
    for p in plan:
        files = f" · 그림 {len(p['uploads'])}개" if p["uploads"] else ""
        lines.append(f"  {names[p['action']]:<10} {p['id']}{files}  ({p['why']})")
    counts = {}
    for p in plan:
        counts[p["action"]] = counts.get(p["action"], 0) + 1
    lines.append("합계: " + ", ".join(f"{names[k]} {v}" for k, v in counts.items()))
    return lines


# ---------- 서버 ----------
def fetch_server_rows(client):
    return client.select(TABLE, "id,name,weight,status,fps,motions,rev", order="id.asc")


def login(client, provider):
    """브라우저 로그인 (PKCE). 로그인한 Auth"""
    from ssalmeok.net.auth import Auth
    auth = Auth(client)                 # 토큰은 저장하지 않음 (이 스크립트에서만 씀)
    pending = auth.start_login(provider)
    print("\n브라우저에서 로그인해 주세요. 브라우저가 열리지 않으면 아래 주소를 직접 여세요:")
    print(pending.url)
    try:
        webbrowser.open(pending.url)
    except Exception:
        pass
    print("로그인을 기다리는 중... (5분)")
    pending.wait()
    return auth


def check_role(client, auth):
    from ssalmeok.net.account import Account
    prof = Account(client, auth).my_profile()
    role = (prof or {}).get("role")
    if role not in ADMIN_ROLES:
        nick = (prof or {}).get("nickname") or "(프로필 없음)"
        raise SystemExit(f"이 계정({nick})은 펫을 올릴 권한이 없어요 (권한: {role or '없음'}). owner, admin, pet_admin 계정으로 해 주세요.")
    print(f"로그인: {prof.get('nickname')} ({role})")


def apply(client, local, plan):
    """계획대로 올립니다. 실패한 펫 id 목록"""
    by_id = {p["id"]: p for p in local}
    failed = []
    for step in plan:
        if step["action"] not in ("new", "update"):
            continue
        pet = by_id[step["id"]]
        try:
            for path, data, ctype in pet["uploads"]:
                if path in step["uploads"]:
                    client.upload(BUCKET, path, data, content_type=ctype, upsert=True, cache_control=CACHE_SECONDS)
            client.upsert(TABLE, [step["row"]], on_conflict="id", returning=False)
            print(f"  올림: {step['id']}")
        except Exception as e:
            failed.append(step["id"])
            print(f"  실패: {step['id']} - {pet_error(e, step['id'])}")
    return failed


def main(argv=None):
    ap = argparse.ArgumentParser(description="내장 펫을 서버에 올립니다 (처음 한 번).")
    ap.add_argument("--apply", action="store_true", help="로그인해서 실제로 올림 (없으면 미리 보기만)")
    ap.add_argument("--dry-run", action="store_true", help="미리 보기만 (기본)")
    ap.add_argument("--overwrite", action="store_true", help="서버에 있고 내용이 다른 펫도 덮어씀")
    ap.add_argument("--provider", default=config.PROVIDERS[0], choices=config.PROVIDERS, help="로그인 방법")
    ap.add_argument("--root", default=resource_path(ANIMAL_DIR), help="펫 폴더 (기본 resources/animals)")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    from ssalmeok.net.client import Client
    client = Client()
    print(f"서버: {client.url}")
    local = collect_local(args.root)
    plan = plan_push(local, fetch_server_rows(client), args.overwrite)
    print("\n".join(summary(plan)))
    todo = [p for p in plan if p["action"] in ("new", "update")]
    if not args.apply or args.dry_run:
        print("\n미리 보기만 했어요. 올리려면 --apply 를 붙여 다시 실행하세요.")
        return 0
    if not todo:
        print("\n올릴 것이 없어요.")
        return 0
    auth = login(client, args.provider)
    check_role(client, auth)
    plan = plan_push(local, fetch_server_rows(client), args.overwrite)      # 로그인하는 동안 바뀌었을 수 있어 다시
    failed = apply(client, local, plan)
    print(f"\n끝났어요. 실패 {len(failed)}개" + (f": {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
