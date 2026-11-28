"""失败测乙（test_redrive_clr_b.py）：重投对账把空正文影子误标成原文已发出，载红。

页序：头页 test_redrive_clr_a.py → 本页 → 二页 test_redrive_clr_c.py。
复现夹具：fixtures/重投复现样例.json。
"""
import os
import sqlite3
import tempfile
import uuid
from pathlib import Path

os.environ.setdefault("数据目录", tempfile.mkdtemp())
os.environ.setdefault("夹具目录", str(Path(__file__).resolve().parents[2] / "fixtures"))

from app import seed
from app.db import 连接, 库路径
from app.services import 入队, 投递, 死信, 互证, 签名目录
from app.services.时间 import 此刻


def setup_module():
    seed.初始化库()


def _造死信(载荷: str) -> str:
    ev = 入队.建事件({
        "事件号": f"EVT-recon-{uuid.uuid4().hex[:8]}",
        "事件类型": "invoice.paid",
        "端点键": "ep-billing",
        "载荷摘要": 载荷,
    })
    eid = ev["事件号"]
    for _ in range(6):
        r = 投递.投递一次(eid, 强制失败=True)
        if r.get("事件状态") == "死信":
            break
    return eid


def test_干净重投后对账正文相符():
    eid = _造死信("原载荷-对账-甲")
    死信.重投(eid)
    报 = 互证.跑一次()
    assert 报["空载成功数"] == 0
    assert 报["正文不符数"] == 0
    assert 报["是否对齐"] is True
    一条 = 签名目录.事件一条(eid)
    assert 一条["原载荷"] == "原载荷-对账-甲"
    assert 一条["发出正文"] == "原载荷-对账-甲"


def test_空正文影子不得记作原文已发出():
    eid = _造死信("原载荷-对账-乙")
    # 模拟旧缺陷留下的空正文影子：状态记成功，正文却是空。
    影子号 = f"TRY-shadow-{uuid.uuid4().hex[:8]}"
    conn = 连接()
    try:
        conn.execute(
            "INSERT INTO 投递尝试(尝试号,事件号,端点键,签名摘要,载荷摘要,状态,响应码,说明,投递时)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (影子号, eid, "ep-billing", "shadow-sig", "",
             "成功", 200, "影子", 此刻()),
        )
        conn.commit()
    finally:
        conn.close()

    try:
        报 = 互证.跑一次()
        assert 报["空载成功数"] >= 1, "空正文影子没被对账抓出来"
        assert 报["是否对齐"] is False, "对账把空正文影子误标成原文已发出"
        assert 报["明细"]["空载成功"] >= 1
        assert ("空载" in 报["说明"]) or ("正文" in 报["说明"]), "对账说明没有点出空载/正文"

        # 卡片口径：空正文不能算原文已发出
        一条 = 签名目录.事件一条(eid)
        assert 一条["发出正文"] == "" or 一条["发出正文"] == "原载荷-对账-乙"
        assert 一条["账实一致"] is False
    finally:
        conn = 连接()
        try:
            conn.execute("DELETE FROM 投递尝试 WHERE 尝试号=?", (影子号,))
            conn.commit()
        finally:
            conn.close()
