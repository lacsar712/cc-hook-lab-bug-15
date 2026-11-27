"""死信重投清错字段读轨审计。"""
from __future__ import annotations

from app.services import rqclr as core
from app.services import rqclr_cutover as cutover
from app.services import rqclr_dualwrite as dual


def audit_summary() -> dict:
    return {
        "title": "死信重投清错字段审计",
        "core": core.dashboard(),
        "cutover": cutover.board(),
        "dualwrite": dual.dual_board(),
        "half": core.half_fix_display(),
    }
