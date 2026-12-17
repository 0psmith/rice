"""관리자 기능 테스트용 가짜 서버: online_fake.FakeCloud 에 관리 RPC 길을 더합니다 (supabase/migrations/20261211000000_admin.sql,
20261214000000_policy.sql 흉내). game_rates / admin_set_rates(예약: p_at, 90초~30일, 남은 예약 바꾸기, 보내지 않은 칸은 가장 늦은
예약에서) / admin_policy_status / current_season / admin_full_reset(20270101000000_full_reset.sql) / admin_flagged /
admin_clear_flag, set_role 의 권한 확인, 기간 순위의 'season'(예전 앱용), 오락실 관리(supabase/migrations/20261216000000_arcade.sql 의 admin_arcade_config / admin_arcade_top /
admin_arcade_void, 사람별 최고 판 p_per_user 는 20261221000000_arcade_top_per_user.sql.
사용자용 arcade_* 는 online_fake.FakeCloud), 운영 우편 관리(supabase/migrations/20261222000000_mail.sql 의
admin_mail_recipients / admin_send_mail / admin_mail_list. 사용자용 mail_inbox / mail_claim 은 online_fake.FakeCloud),
퀘스트 설정 바꾸기(20261231000000_quests.sql 의 admin_set_quests, 사용자용 quest_* 는 online_fake.FakeCloud). 진짜 네트워크와 진짜 저장 폴더는 쓰지 않습니다."""
import datetime
import json
import re

from online_fake import FakeCloud, err, iso, parse_iso

RATE_KEYS = ("exp", "grow", "coin", "gem", "gacha_animal", "gacha_coin", "gacha_cost")
RANGES = {k: (0.1, 10) for k in RATE_KEYS}
RANGES["gacha_animal"] = (0.01, 1)
ROLES = ("user", "admin", "owner")          # set_role 이 받는 권한 (예전 펫 담당 pet_admin 은 서버도 거절: role_invalid)


class AdminCloud(FakeCloud):
    def __init__(self):
        super().__init__()
        self.rates = {k: 1 for k in RATE_KEYS if not k.startswith("gacha_")}
        self.seasons = [{"id": 1, "name": "시즌 1", "started_at": "2026-10-31T15:00:00+00:00"}]   # 한국 시각 11월 1일
        self.min_version = None
        self.cleared = []               # 푼 사용자
        self.admin_fail = False         # 관리 RPC 를 서버 오류(500)로 답함
        self.season_fail = False        # current_season 을 서버 오류(500)로 답함
        self.flag_rows = {}             # uid -> {level, total, updated_at} (admin_flagged 에 보일 값)
        self.arcade_top_old = False     # admin_arcade_top 이 p_per_user 를 모르는 예전 서버 (20261221000000 전)
        s = self.srv
        s.on("POST", "/rest/v1/rpc/admin_set_rates", self._set_rates)
        s.on("POST", "/rest/v1/rpc/admin_policy_status", self._policy_status)
        s.on("POST", "/rest/v1/rpc/current_season", self._current_season)
        s.on("POST", "/rest/v1/rpc/admin_full_reset", self._full_reset)
        s.on("POST", "/rest/v1/rpc/admin_flagged", self._flagged)
        s.on("POST", "/rest/v1/rpc/admin_clear_flag", self._clear_flag)
        s.on("POST", "/rest/v1/rpc/set_role", self._set_role_checked)
        s.on("POST", "/rest/v1/rpc/admin_arcade_config", self._arcade_config)
        s.on("POST", "/rest/v1/rpc/admin_arcade_top", self._arcade_top)
        s.on("POST", "/rest/v1/rpc/admin_arcade_void", self._arcade_void)
        s.on("POST", "/rest/v1/rpc/admin_set_notice", self._set_notice)
        s.on("POST", "/rest/v1/rpc/admin_mail_recipients", self._mail_recipients)
        s.on("POST", "/rest/v1/rpc/admin_send_mail", self._send_mail)
        s.on("POST", "/rest/v1/rpc/admin_mail_list", self._mail_list)
        self.mail_sends = []            # admin_send_mail 로 받은 요청 본문
        s.on("POST", "/rest/v1/rpc/admin_game_log", self._game_log)
        self.log_asks = []              # admin_game_log 로 받은 요청 본문
        s.on("POST", "/rest/v1/rpc/admin_set_quests", self._set_quests)
        self.quest_sets = []            # admin_set_quests 로 받은 p_defs
        s.on("POST", "/rest/v1/rpc/admin_sets", self._admin_sets)
        s.on("POST", "/rest/v1/rpc/admin_save_set", self._save_set)
        s.on("POST", "/rest/v1/rpc/admin_delete_set", self._delete_set)
        self.set_saves = []             # admin_save_set 으로 받은 본문

    def role(self, req):
        u = self.users.get(self.uid_of(req)) or {}
        return (u.get("profile") or {}).get("role")

    def is_admin(self, req):
        return self.role(req) in ("admin", "owner")

    def _guard(self, req):
        if self.uid_of(req) is None:
            return err("not_logged_in")
        if not self.is_admin(req):
            return err("not_admin")
        if self.admin_fail:
            return 500, {"message": "서버 오류 흉내"}
        return None

    def _set_notice(self, req):
        """admin_set_notice: 관리자만, 4000자까지, 끝의 빈 줄·공백을 지움, 글이 바뀌면 정책 번호를 올림"""
        bad = self._guard(req)
        if bad:
            return bad
        text = (req.json() or {}).get("p_text")
        if not isinstance(text, str):
            return err("notice_invalid")
        text = text.replace("\r\n", "\n").rstrip(" \t\n")
        if len(text) > 4000:
            return err("notice_invalid")
        if text != self.notice["text"]:
            self.notice = {"text": text, "updated_at": iso(self.server_time())}
            self.bump()
        return 200, dict(self.notice)

    def _set_quests(self, req):
        """admin_set_quests (20261231000000_quests.sql): 보내지 않은 칸은 그대로, 이상한 줄·같은 id·같은 종류의 도전과제·12줄 넘음·
        있던 id 지우기·종류 바꾸기는 거절(quest_config_invalid). 바뀌면 정책 번호를 올림"""
        from ssalmeok.core.quest import clean_line
        bad = self._guard(req)
        if bad:
            return bad
        defs = (req.json() or {}).get("p_defs")
        self.quest_sets.append(defs)
        if not isinstance(defs, dict) or set(defs) - {"v", "daily", "weekly", "achievements"}:
            return err("quest_config_invalid")
        res = {"v": 1}
        for sec in ("daily", "weekly", "achievements"):
            if sec not in defs:
                res[sec] = self.quests[sec]
                continue
            lines = defs[sec]
            if not isinstance(lines, list) or (sec != "achievements" and len(lines) > 12):
                return err("quest_config_invalid")
            ids, kinds, out = set(), set(), []
            for line in lines:
                c = clean_line(sec, line)
                if c is None or c["id"] in ids or (sec == "achievements" and c["type"] in kinds):
                    return err("quest_config_invalid")
                ids.add(c["id"])
                kinds.add(c["type"])
                out.append(c)
            new = {(c["id"], c["type"]) for c in out}
            if any((o["id"], o["type"]) not in new for o in self.quests[sec]):
                return err("quest_config_invalid")
            res[sec] = out
        if len(json.dumps(res, ensure_ascii=False)) > 8192:
            return err("quest_config_invalid")
        self.quests = res
        self.bump()
        return 200, res

    def drop_sets(self):
        """세트 도전과제 함수가 없는 예전 서버 흉내 (404)"""
        self.sets_old = True
        for name in ("admin_sets", "admin_save_set", "admin_delete_set"):
            self.srv.routes.pop(("POST", f"/rest/v1/rpc/{name}"), None)

    def _admin_sets(self, req):
        bad = self._guard(req)
        if bad:
            return bad
        return 200, [dict({k: v for k, v in s.items() if k != "deleted"},
                          claimed=sum(1 for (_u, a), n in self.quest_ach.items() if a == s["id"] and n >= 1))
                     for s in self.set_rows if not s.get("deleted")]

    def _save_set(self, req):
        """admin_save_set (20270101000060_collect_sets.sql): p_id 가 없으면 새 번호, 규칙은 앱 clean_set 과 같음"""
        from ssalmeok.core.quest import clean_set
        bad = self._guard(req)
        if bad:
            return bad
        b = req.json() or {}
        self.set_saves.append(b)
        sid, d = b.get("p_id"), b.get("p_def")
        row = clean_set(dict(d, id=sid or "set_1", name=str(d.get("name")).strip())) if isinstance(d, dict) else None
        if row is None:
            return err("set_invalid")
        if sid is None:
            if sum(1 for s in self.set_rows if not s.get("deleted")) >= 40:
                return err("set_limit")
            row["id"] = f"set_{len(self.set_rows) + 1}"
            self.set_rows.append(row)
        else:
            i = next((i for i, s in enumerate(self.set_rows) if s["id"] == sid and not s.get("deleted")), None)
            if i is None:
                return err("set_missing")
            self.set_rows[i] = row
        self.bump()
        return 200, row

    def _delete_set(self, req):
        bad = self._guard(req)
        if bad:
            return bad
        s = next((s for s in self.set_rows if s["id"] == (req.json() or {}).get("p_id") and not s.get("deleted")), None)
        if s is None:
            return err("set_missing")
        s["deleted"] = True
        self.bump()
        return 200, None

    def _set_rates(self, req):
        bad = self._guard(req)
        if bad:
            return bad
        b = req.json() or {}
        p = b.get("p_rates")
        if not isinstance(p, dict):
            return err("rates_invalid")
        nxt = self.rate_next()
        cur = dict(nxt["rates"]) if nxt else self.current_rates()     # 보내지 않은 칸은 가장 늦은 예약(없으면 지금 값)
        for k, v in p.items():
            if k not in RATE_KEYS or isinstance(v, bool) or not isinstance(v, (int, float)):
                return err("rates_invalid")
            v = round(v, 2)
            lo, hi = RANGES[k]
            if not lo <= v <= hi:
                return err("rates_invalid")
            cur[k] = v
        at = parse_iso(b.get("p_at")) if b.get("p_at") is not None else self.default_at()
        if at is None:
            return err("policy_invalid")
        bad = self.check_at(at)
        if bad:
            return bad
        now = self.server_time()
        self.rate_schedule = [r for r in self.rate_schedule if r["at"] <= now] + [{"rates": dict(cur), "at": at}]
        self.bump()
        return 200, dict(cur, rates=dict(cur), at=iso(at))

    def _policy_status(self, req):
        bad = self._guard(req)
        if bad:
            return bad
        now = self.server_time()
        live = {u: v for u, v in self.seen.items() if now - v["seen_at"] <= 15 * 60}
        nxt = self.rate_next()
        content = sorted(({"kind": r["kind"], "id": r["id"], "at": r["effective_at"]} for r in self.content.values()
                          if (parse_iso(r.get("effective_at")) or 0) > now), key=lambda c: parse_iso(c["at"]))
        users = [{"nickname": ((self.users.get(u) or {}).get("profile") or {}).get("nickname"), "version": v["version"],
                  "app_version": v["app_version"], "seen_at": iso(v["seen_at"])}
                 for u, v in sorted(live.items(), key=lambda kv: -kv[1]["seen_at"])]
        return 200, {"version": self.policy_version, "now": iso(now),
                     "rates_next": None if nxt is None else {"rates": dict(nxt["rates"]), "at": iso(nxt["at"])},
                     "content_next": content, "online": len(live),
                     "seen": sum(1 for v in live.values() if v["version"] >= self.policy_version), "users": users}

    def _current_season(self, req):
        if self.season_fail:
            return 500, {"message": "서버 오류 흉내"}
        return 200, [dict(self.seasons[-1])]

    def _full_reset(self, req):
        """admin_full_reset: 관리자·주인, 확인 문구 '전체 초기화', 앱 버전. FakeCloud.full_reset 으로 모두 새로"""
        bad = self._guard(req)
        if bad:
            return bad
        b = req.json() or {}
        if str(b.get("p_confirm") or "").strip() != "전체 초기화":
            return err("reset_confirm_mismatch")
        if not b.get("p_min_version"):
            return err("version_invalid")
        with self.lock:
            saves = sum(1 for u in self.users.values() if u.get("save"))
            sid = self.full_reset()
            self.min_version = b["p_min_version"]
            welcome = sum(1 for u in self.users.values() if u.get("profile"))
        return 200, {"season": sid, "archived": saves, "saves": saves, "welcome": welcome}

    def _flagged(self, req):
        bad = self._guard(req)
        if bad:
            return bad
        out = []
        for uid in sorted(self.flagged):
            prof = (self.users.get(uid) or {}).get("profile") or {}
            extra = self.flag_rows.get(uid, {})
            out.append({"user_id": uid, "nickname": prof.get("nickname"), "level": extra.get("level", 1),
                        "total": extra.get("total", 0), "flag_reason": self.flag_reasons.get(uid),
                        "updated_at": extra.get("updated_at", "2026-12-04T04:05:00+00:00")})
        return 200, out

    def _clear_flag(self, req):
        bad = self._guard(req)
        if bad:
            return bad
        target = (req.json() or {}).get("target")
        if target not in self.flagged:
            return err("not_found")
        self.flagged.discard(target)
        self.flag_reasons.pop(target, None)
        self.cleared.append(target)
        return 204, None

    def _arcade_config(self, req):
        """서버 admin_arcade_config: 준 칸만 바꿈 (games 는 게임·칸마다). 모르는 칸·범위 밖·소수는 arcade_config_invalid.
        판 보석 칸(gem_score·daily_cap)은 무시하고 daily_cap 0 을 지킴 (20261231000001_arcade_no_gems.sql)"""
        bad = self._guard(req)
        if bad:
            return bad
        p = (req.json() or {}).get("p_config")
        if not isinstance(p, dict):
            return err("arcade_config_invalid")
        cur = self.arcade_cfg()
        for ck, v in p.items():
            if ck in ("gem_score", "daily_cap"):
                continue
            if ck == "games":
                if not isinstance(v, dict):
                    return err("arcade_config_invalid")
                for gk, gv in v.items():
                    if gk not in self.ARCADE_GAMES or not isinstance(gv, dict):
                        return err("arcade_config_invalid")
                    for sk, sv in gv.items():
                        spec = self.ARCADE_GAMES[gk].get(sk)
                        n = None if spec is None else self.arcade_num(sv, spec[0], spec[1], spec[3])
                        if n is None:
                            return err("arcade_config_invalid")
                        n = round(n, 2)
                        cur["games"][gk][sk] = int(n) if n == int(n) else n
            else:
                spec = self.ARCADE_SPEC.get(ck)
                n = None if spec is None else self.arcade_num(v, spec[0], spec[1], spec[3])
                if n is None:
                    return err("arcade_config_invalid")
                cur[ck] = n
        cur = dict(self.arcade_clean(cur), daily_cap=0)
        if not cur["weekly_bonus"] >= cur["weekly_bonus_2"] >= cur["weekly_bonus_3"]:     # 1등 >= 2등 >= 3등
            return err("arcade_config_invalid")
        if len(json.dumps(cur, ensure_ascii=False)) > 4096:
            return err("arcade_config_invalid")
        self.arcade = cur
        self.bump()
        return 200, dict(cur)

    def _arcade_top(self, req):
        bad = self._guard(req)
        if bad:
            return bad
        body = req.json() or {}
        if self.arcade_top_old and "p_per_user" in body:               # 20261221000000 을 올리기 전 서버: 그런 함수 없음
            return 404, {"code": "PGRST202", "message": "Could not find the function public.admin_arcade_top(p_game, p_per_user)"}
        game = body.get("p_game")
        if game not in self.ARCADE_GAMES:
            return err("arcade_game_invalid")
        cur = self.arcade_week(0)
        rows = [r for r in self.arcade_runs.values() if r["game"] == game and r["week"] == cur and r["status"] == "done"
                and self.arcade_eligible(r["user_id"])]
        rows.sort(key=lambda r: (-r["score"], r["ended_at"], r["id"]))
        if body.get("p_per_user"):                                        # 사람마다 최고 판 하나 (기본값 false 는 모든 판)
            seen = set()
            rows = [r for r in rows if not (r["user_id"] in seen or seen.add(r["user_id"]))]
        return 200, [{"run_id": r["id"], "nickname": self.users[r["user_id"]]["profile"]["nickname"], "score": r["score"],
                      "seconds": r["seconds"], "at": iso(r["ended_at"])} for r in rows[:10]]

    def _arcade_void(self, req):
        bad = self._guard(req)
        if bad:
            return bad
        run = self.arcade_runs.get((req.json() or {}).get("p_run_id"))
        if run is None:
            return err("arcade_run_invalid")
        run.update(status="void", reason="admin")
        return 200, True

    def _set_role_checked(self, req):
        """서버 set_role 과 같은 확인: 주인만, 아는 권한만, 마지막 주인은 내리지 못함"""
        if self.role(req) != "owner":
            return err("not_owner")
        b = req.json() or {}
        if b.get("new_role") not in ROLES:
            return err("role_invalid")
        target = self.users.get(b.get("target"))
        if not target or not target.get("profile"):
            return err("not_found")
        prof = target["profile"]
        owners = [u for u in self.users.values() if (u.get("profile") or {}).get("role") == "owner"]
        if prof["role"] == "owner" and b["new_role"] != "owner" and len(owners) <= 1:
            return err("last_owner")
        prof["role"] = b["new_role"]
        return 200, prof

    def period_range(self, period, back):
        """FakeCloud 의 기간에 'season'(지금 시즌 시작일 ~ 내일, back 0만) 더하기"""
        if period == "season":
            if back != 0:
                return None
            start = datetime.datetime.fromisoformat(self.seasons[-1]["started_at"])
            kst = datetime.timezone(datetime.timedelta(hours=9))
            return start.astimezone(kst).date(), self.today + datetime.timedelta(days=1)
        return super().period_range(period, back)

    # ----- 운영 우편 (supabase/migrations/20261222000000_mail.sql 흉내) -----
    TRIM = " \t\r\n　"

    def mail_targets(self, names, to_all):
        """서버 private.mail_targets: (받을 uid 목록, 모르는 닉네임 목록, None) 또는 (None, None, 오류 답)"""
        if to_all:
            return list(self.users), [], None
        clean, seen = [], set()
        for n in names or []:
            n = (n or "").strip(self.TRIM)
            if n and n.lower() not in seen:
                seen.add(n.lower())
                clean.append(n)
        if not 1 <= len(clean) <= 100:
            return None, None, err("mail_to_invalid")
        by_nick = {u["profile"]["nickname"].lower(): uid for uid, u in self.users.items() if u.get("profile")}
        return ([by_nick[n.lower()] for n in clean if n.lower() in by_nick],
                [n for n in clean if n.lower() not in by_nick], None)

    @staticmethod
    def items_ok(items):
        """서버 private.mail_items_ok"""
        kinds = ("animal", "skin", "effect", "font", "crop", "level", "auto", "basket", "boost", "lboost", "slot", "walk_slot", "frame")
        return isinstance(items, list) and len(items) <= 20 and all(
            isinstance(it, dict) and set(it) == {"kind", "id", "n"} and it["kind"] in kinds and isinstance(it["id"], str)
            and re.fullmatch(r"[a-z0-9_]{0,32}", it["id"]) and isinstance(it["n"], int) and not isinstance(it["n"], bool)
            and 1 <= it["n"] <= 100 for it in items)

    def _mail_recipients(self, req):
        bad = self._guard(req)
        if bad:
            return bad
        b = req.json() or {}
        uids, missing, bad = self.mail_targets(b.get("p_nicknames"), b.get("p_all"))
        if bad:
            return bad
        return 200, {"count": len(set(uids)), "missing": missing}

    def _send_mail(self, req):
        bad = self._guard(req)
        if bad:
            return bad
        b = req.json() or {}
        self.mail_sends.append(b)
        title = (b.get("p_title") or "").strip(self.TRIM)
        body = (b.get("p_body") or "").replace("\r\n", "\n").rstrip(" \t\n")
        gems, coins = b.get("p_gems"), b.get("p_coins")
        items = b.get("p_items") or []
        if (not 1 <= len(title) <= 40 or len(body) > 500 or not isinstance(gems, int) or not 0 <= gems <= 1000
                or not isinstance(coins, int) or not 0 <= coins <= 10_000_000 or not self.items_ok(items)):
            return err("mail_invalid")
        at = parse_iso(b.get("p_expires_at"))
        now = self.server_time()
        if at is not None and not now + 600 <= at <= now + 365 * 86400:
            return err("mail_expiry_invalid")
        uids, missing, bad = self.mail_targets(b.get("p_nicknames"), b.get("p_all"))
        if bad:
            return bad
        if missing:
            return err("mail_unknown_nickname", details=", ".join(missing))
        me = self.uid_of(req)
        mid = self.add_ops_mail(uids, title, body, gems, coins, at, bool(b.get("p_all")),
                                by=(self.users[me].get("profile") or {}).get("nickname"), items=items)
        return 200, {"id": mid, "recipients": len(set(uids))}

    def _mail_list(self, req):
        bad = self._guard(req)
        if bad:
            return bad
        with self.lock:
            out = []
            for m in sorted(self.ops_mail.values(), key=lambda m: -m["id"])[:30]:
                box = [b for b in self.ops_box if b["mail_id"] == m["id"]]
                out.append({"id": m["id"], "title": m["title"], "body": m["body"], "gems": m["gems"], "coins": m["coins"],
                            "items": m["items"], "to_all": m["to_all"], "recipients": len(box),
                            "claimed": sum(b["claimed_at"] is not None for b in box), "created_at": iso(m["created_at"]),
                            "expires_at": None if m["expires_at"] is None else iso(m["expires_at"]), "by": m["by"]})
            return 200, out

    # ----- 플레이 기록 (supabase/migrations/20261223000000_game_log.sql 흉내, 사용자가 보내는 log_events 는 online_fake.FakeCloud) -----
    def _game_log(self, req):
        bad = self._guard(req)
        if bad:
            return bad
        b = req.json() or {}
        self.log_asks.append(b)
        name = (b.get("p_nickname") or "").strip(self.TRIM).lower()
        found = [(uid, u["profile"]["nickname"]) for uid, u in self.users.items()
                 if u.get("profile") and u["profile"]["nickname"].lower() == name]
        if not found:
            return err("game_log_unknown_nickname")
        uid, nick = found[0]
        limit = min(max(b.get("p_limit") or 100, 1), 200)
        kinds = b.get("p_kinds") or []
        with self.lock:
            rows = sorted((g for g in self.log_rows if g["user_id"] == uid and (not kinds or g["kind"] in kinds)),
                          key=lambda g: (-g["created_at"], -g["id"]))[:limit]
            return 200, {"nickname": nick, "rows": [
                {"id": g["id"], "at": iso(g["at"]), "created_at": iso(g["created_at"]), "device_id": g["device_id"],
                 "device_name": next((d.get("p_device_name") for u, d in reversed(self.devices)
                                     if u == uid and d.get("p_device_id") == g["device_id"]), None), "app_version": g["app_version"],
                 "kind": g["kind"], "data": g["data"]} for g in rows]}
