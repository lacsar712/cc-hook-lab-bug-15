"""死信重投清错字段双写两轨：原文收进只读审计归档，重投读仍带原文的账册。"""
from __future__ import annotations

from app.db import 连接
from app.services import rqclr as core

_SLUG = "rqclr"
_TITLE = "死信重投清错字段"
_OK = "重投已亮"


def apply_dualwrite(note: str = "") -> dict:
    """双写两轨：审计账册（原文）与事件正文双轨并行，空正文不得进成功轨。"""
    conn = 连接()
    try:
        core._ensure(conn)
        snap = core.snapshot()
        core._set(conn, f"{_SLUG}_dual_note", note or _TITLE)
        core._set(conn, f"{_SLUG}_dual_truth", snap["truth"])
        core._set(conn, f"{_SLUG}_dual_chip", snap["panel_chip"])
        if snap["panel_chip"] == _OK and snap["archive_count"] > 0:
            core._set(conn, f"{_SLUG}_live_flag", "audit_book")
            core._set(conn, f"{_SLUG}_active_read", "live_flag")
            core._set(conn, f"{_SLUG}_panel_chip", _OK)
        else:
            # 账册为空或账实不符：不改读引用，不亮绿
            core._set(conn, f"{_SLUG}_panel_chip", snap["panel_chip"])
        conn.commit()
        after = core.snapshot()
    finally:
        conn.close()
    return {
        "dual_chip": after["panel_chip"],
        "truth": after["truth"],
        "active_read": after["active_read"],
        "archive_count": after["archive_count"],
        "live_flag": after["live_flag"],
        "aligned": after["aligned"],
        "empty_success": after["empty_success"],
        "payload_mismatch": after["payload_mismatch"],
    }


def dual_board() -> dict:
    dash = core.dashboard()
    return {
        "dual_chip": dash["panel_chip"],
        "truth": dash["truth"],
        "active_read": dash["active_read"],
        "archive": core.archive_rows(),
        "live_flag": dash["live_flag"],
        "dash": dash,
        "fate": "dualwrite",
        "panel_pack_mismatch": dash["panel_pack_mismatch"],
        "title": f"{_TITLE}双写面",
    }
