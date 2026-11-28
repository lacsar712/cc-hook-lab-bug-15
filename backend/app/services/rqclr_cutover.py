"""死信重投清错字段切流账册：锁审计账册指纹，空载未清则拒回刷。"""
from __future__ import annotations

from app.db import 连接
from app.services import rqclr as core

_SLUG = "rqclr"
_TITLE = "死信重投清错字段"
_OK = "重投已亮"


def append_cutover(ref_id: int, note: str = "") -> dict:
    """把重投审计账册按 ref_id 锁进切流账册；账实不符则拒绝切流。"""
    conn = 连接()
    try:
        core._ensure(conn)
        snap = core.snapshot()
        if snap["panel_chip"] != _OK:
            core._set(conn, f"{_SLUG}_cutover_note_{ref_id}", "拒切：" + str(snap.get("truth")))
            conn.commit()
            return {
                "ref_id": ref_id,
                "note": note,
                "accepted": False,
                "reason": "账实不符，拒绝切流",
                "panel": snap["panel_chip"],
                "truth": snap["truth"],
                "active_read": snap["active_read"],
                "cutover_fp": snap["cutover_fp"],
                "reject_refresh": snap["reject_refresh"],
            }
        core._set(conn, f"{_SLUG}_cutover_note_{ref_id}", note or _TITLE)
        core._set(conn, f"{_SLUG}_cutover_fp", snap["cutover_fp"])
        core._set(conn, f"{_SLUG}_reject_refresh", "1")
        core._set(conn, f"{_SLUG}_active_read", "cutover_book")
        core._set(conn, f"{_SLUG}_panel_chip", _OK)
        conn.commit()
    finally:
        conn.close()
    return {
        "ref_id": ref_id,
        "note": note,
        "accepted": True,
        "panel": core.panel_chip(),
        "truth": core.truth_flag(),
        "active_read": core.active_read_ref(),
        "cutover_fp": core.cutover_fp(),
        "reject_refresh": core.reject_refresh(),
    }


def board() -> dict:
    dash = core.dashboard()
    dash["fate"] = "cutover_book"
    return dash
