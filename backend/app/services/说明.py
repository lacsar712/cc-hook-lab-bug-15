from __future__ import annotations
from app.services import 签名目录


def 仓情() -> dict:
    from app.services import rqclr as _rqclr
    _snap = _rqclr.dashboard()
    return {
        "产品": "投递台",
        "领域": "应用开发/全栈开发",
        "主链": "端点登记→事件入队→签名投递→失败重试与死信→投递账互证",
        "声明": "Webhook投递控制台，非工单客服/OA/CRM，非数据工程采集入库",
        "概览": 签名目录.概览(),
        "rqclr_board": _snap,
        "rqclr_chip": _snap.get("panel_chip"),
        "rqclr_truth": _snap.get("truth"),
        "rqclr_aligned": bool(_snap.get("aligned")),
        "rqclr_title": "死信重投清错字段",
    }


def 主链说明() -> str:
    return 仓情()["主链"]
