"""收口面回归：页灯不得假绿，空正文影子必须转红，读引用须在带原文的账册轨。

页序：头页 test_redrive_clr_a.py → 二页 test_redrive_clr_b.py → 三页 test_redrive_clr_c.py
→ 本页 test_redrive_clr_d.py。
"""
import os
import tempfile
import uuid
from pathlib import Path

os.environ.setdefault("数据目录", tempfile.mkdtemp())
os.environ.setdefault("夹具目录", str(Path(__file__).resolve().parents[2] / "fixtures"))

from app import seed
from app.db import 连接
from app.services import 入队, 投递, 死信, rqclr, rqclr_cutover, rqclr_dualwrite, 签名目录
from app.services.时间 import 此刻


def setup_module():
    seed.初始化库()


def _造死信(载荷: str) -> str:
    ev = 入队.建事件({
        "事件号": f"EVT-board-{uuid.uuid4().hex[:8]}",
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


def test_重投后页灯由审计账册亮起而非涂绿():
    eid = _造死信("原载荷-灯-1")
    死信.重投(eid)
    看板 = rqclr.dashboard()
    assert 看板["panel_chip"] == 看板["truth"] == "重投已亮"
    assert 看板["active_read"] == "live_flag", "重投后应读带原文的账册轨"
    assert 看板["archive_count"] >= 1
    assert 看板["aligned"] is True
    assert 看板["panel_pack_mismatch"] is False


def test_空正文影子把页灯拉红():
    eid = _造死信("原载荷-灯-2")
    影子号 = f"TRY-poison-{uuid.uuid4().hex[:8]}"
    conn = 连接()
    try:
        conn.execute(
            "INSERT INTO 投递尝试(尝试号,事件号,端点键,签名摘要,载荷摘要,状态,响应码,说明,投递时)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (影子号, eid, "ep-billing", "s", "", "成功", 200, "影子", 此刻()),
        )
        conn.commit()
    finally:
        conn.close()
    try:
        看板 = rqclr.dashboard()
        assert 看板["panel_chip"] == "清错字段"
        assert 看板["truth"] == "清错字段"
        assert 看板["empty_success"] >= 1
        assert 看板["aligned"] is False
        # 半修展示不再自报 half_fixed=True
        assert rqclr.half_fix_display()["half_fixed"] is False
        # 切流拒回刷：账实不符时不得接受切流
        切 = rqclr_cutover.append_cutover(7, "脏账")
        assert 切["accepted"] is False
    finally:
        # 清掉自己投的毒，避免污染同库后续用例
        conn = 连接()
        try:
            conn.execute("DELETE FROM 投递尝试 WHERE 尝试号=?", (影子号,))
            conn.commit()
        finally:
            conn.close()


def test_双写只在账册有原文且账实相符时改读轨():
    eid = _造死信("原载荷-双写-3")
    死信.重投(eid)
    双 = rqclr_dualwrite.apply_dualwrite("ok")
    assert 双["aligned"] is True
    assert 双["active_read"] == "live_flag"
    assert 双["archive_count"] >= 1
    assert 双["empty_success"] == 0 and 双["payload_mismatch"] == 0


def test_空正文死信拒发且不改写事件():
    conn = 连接()
    try:
        conn.execute(
            "INSERT INTO 事件(事件号,事件类型,端点键,载荷摘要,状态,入队时,更新时)"
            " VALUES ('EVT-empty-board','x.fail','ep-billing','','死信','2026','2026')"
        )
        conn.execute(
            "INSERT INTO 死信(死信号,事件号,端点键,失败次数,末次原因,原载荷,状态,入匣时)"
            " VALUES ('DL-empty-board','EVT-empty-board','ep-billing',3,'x','','待处置','2026')"
        )
        conn.commit()
    finally:
        conn.close()
    try:
        死信.重投("EVT-empty-board")
        raise AssertionError("空正文死信不应被发出")
    except ValueError:
        pass
    one = 签名目录.事件一条("EVT-empty-board")
    assert one["状态"] == "死信"
    assert one["死信"]["状态"] == "待处置"
    assert not [a for a in one["尝试"] if a["状态"] == "成功"]
