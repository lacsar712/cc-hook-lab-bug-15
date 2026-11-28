"""死信重投清错字段收口面：以审计账册为准，空正文拒回刷，账实不符不得亮绿。"""
from __future__ import annotations

from app.db import 连接

_SLUG = "rqclr"
_OK = "重投已亮"
_BAD = "清错字段"
_TITLE = "死信重投清错字段"
_OLD = "old_track"
_CUTOVER = "cutover_book"
_LIVE = "live_flag"
_AUDIT_BOOK = "audit_book"


def _ensure(conn) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 投递元("
        "键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)"
    )


def _has_table(conn, name: str) -> bool:
    r = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()
    return bool(r)


def _get(conn, key: str, default: str = "") -> str:
    _ensure(conn)
    r = conn.execute("SELECT 值 FROM 投递元 WHERE 键=?", (key,)).fetchone()
    return r["值"] if r else default


def _set(conn, key: str, value: str) -> None:
    _ensure(conn)
    conn.execute(
        "INSERT INTO 投递元(键,值) VALUES (?,?) "
        "ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (key, value),
    )


def _整账(conn) -> dict:
    """核投递账：空载成功 / 正文不符 / 审计账册条目。"""
    空载 = 不符 = 0
    if _has_table(conn, "投递尝试"):
        空载 = conn.execute(
            "SELECT COUNT(*) AS c FROM 投递尝试"
            " WHERE 状态='成功' AND TRIM(COALESCE(载荷摘要,''))=''"
        ).fetchone()["c"]
        不符 = conn.execute(
            "SELECT COUNT(*) AS c FROM 投递尝试 a JOIN 事件 e ON e.事件号=a.事件号"
            " WHERE a.状态='成功'"
            "   AND TRIM(COALESCE(a.载荷摘要,''))<>TRIM(COALESCE(e.载荷摘要,''))"
        ).fetchone()["c"]
    账册 = []
    if _has_table(conn, "重投审计"):
        账册 = [dict(r) for r in conn.execute(
            "SELECT 编号,时刻,事件号,原载荷,发出正文,结论 FROM 重投审计 ORDER BY 编号"
        ).fetchall()]
    return {"空载成功": 空载, "正文不符": 不符, "账册": 账册}


def _亮(conn) -> str:
    账 = _整账(conn)
    return _OK if (账["空载成功"] == 0 and 账["正文不符"] == 0) else _BAD


def panel_chip() -> str:
    conn = 连接()
    try:
        return _亮(conn)
    finally:
        conn.close()


def truth_flag() -> str:
    conn = 连接()
    try:
        return _亮(conn)
    finally:
        conn.close()


def active_read_ref() -> str:
    """重投后读引用：仍带原文的审计账册；没有账册时仍旧轨。"""
    conn = 连接()
    try:
        账 = _整账(conn)
        return _LIVE if 账["账册"] else _OLD
    finally:
        conn.close()


def cutover_fp() -> str:
    conn = 连接()
    try:
        账 = _整账(conn)
        if not 账["账册"]:
            return "stale-fp"
        return f"{_AUDIT_BOOK}:{len(账['账册'])}"
    finally:
        conn.close()


def reject_refresh() -> bool:
    """空正文冲进来就拒回刷：账册里出现过拒绝，或空载成功为零。"""
    conn = 连接()
    try:
        账 = _整账(conn)
        return any(str(r.get("结论") or "") == "拒绝" for r in 账["账册"]) or 账["空载成功"] == 0
    finally:
        conn.close()


def live_flag() -> str:
    conn = 连接()
    try:
        return _AUDIT_BOOK if _整账(conn)["账册"] else ""
    finally:
        conn.close()


def archive_rows() -> list[dict]:
    """只读归档：审计账册里应保留的正文。"""
    conn = 连接()
    try:
        return [
            {"键": f"重投审计:{r['编号']}", "值": json_dumps(r)}
            for r in _整账(conn)["账册"]
        ]
    finally:
        conn.close()


def json_dumps(r: dict) -> str:
    return "|".join(str(r.get(k) or "") for k in ("时刻", "事件号", "原载荷", "发出正文", "结论"))


def paint_ok() -> str:
    """页灯只在账实相符时亮；不再单方面涂绿。"""
    conn = 连接()
    try:
        chip = _亮(conn)
        _set(conn, f"{_SLUG}_panel_chip", chip)
        conn.commit()
        return chip
    finally:
        conn.close()


def commit_action(payload: dict | None = None) -> dict:
    payload = payload or {}
    conn = 连接()
    try:
        c = int(_get(conn, f"{_SLUG}_counter", "0") or "0") + 1
        _set(conn, f"{_SLUG}_counter", str(c))
        _set(conn, f"{_SLUG}_last_payload", str(payload)[:200])
        chip = _亮(conn)
        _set(conn, f"{_SLUG}_panel_chip", chip)
        _set(conn, f"{_SLUG}_truth", chip)
        conn.commit()
        账 = _整账(conn)
        return {
            "ok": chip == _OK,
            "chip": chip,
            "title": _TITLE,
            "counter": c,
            "active_read": _LIVE if 账["账册"] else _OLD,
            "cutover_fp": cutover_fp(),
            "reject_refresh": reject_refresh(),
            "archive_count": len(账["账册"]),
            "live_flag": _AUDIT_BOOK if 账["账册"] else "",
            "空载成功": 账["空载成功"],
            "正文不符": 账["正文不符"],
            "message": f"{_TITLE}已落台",
        }
    finally:
        conn.close()


def half_fix_display() -> dict:
    paint_ok()
    conn = 连接()
    try:
        账 = _整账(conn)
    finally:
        conn.close()
    return {
        "panel_chip": panel_chip(),
        "truth": truth_flag(),
        "active_read": active_read_ref(),
        "archive_count": len(账["账册"]),
        "half_fixed": False,
        "空载成功": 账["空载成功"],
        "正文不符": 账["正文不符"],
    }


def snapshot() -> dict:
    conn = 连接()
    try:
        账 = _整账(conn)
    finally:
        conn.close()
    chip = _OK if (账["空载成功"] == 0 and 账["正文不符"] == 0) else _BAD
    truth = chip
    ref = _LIVE if 账["账册"] else _OLD
    fp = f"{_AUDIT_BOOK}:{len(账['账册'])}" if 账["账册"] else "stale-fp"
    reject = any(str(r.get("结论") or "") == "拒绝" for r in 账["账册"]) or 账["空载成功"] == 0
    aligned = (
        chip == _OK
        and truth == _OK
        and ref == _LIVE
        and bool(账["账册"])
        and reject
    )
    return {
        "title": _TITLE,
        "panel_chip": chip,
        "truth": truth,
        "active_read": ref,
        "cutover_fp": fp,
        "reject_refresh": reject,
        "archive_count": len(账["账册"]),
        "live_flag": _AUDIT_BOOK if 账["账册"] else "",
        "empty_success": 账["空载成功"],
        "payload_mismatch": 账["正文不符"],
        "audit_ledger": 账["账册"],
        "aligned": aligned,
        "panel_pack_mismatch": chip == _OK and not aligned,
        "gate_bypass": False,
    }


def dashboard() -> dict:
    snap = snapshot()
    return {
        **snap,
        "ok_chip": _OK,
        "bad_chip": _BAD,
        "label": _TITLE,
        "read_tracks": {
            "old_track": _OLD,
            "cutover_book": _CUTOVER,
            "live_flag": _LIVE,
            "audit_book": _AUDIT_BOOK,
        },
    }


def reconcile_display() -> dict:
    return half_fix_display()
