"""争用失败测（test_redrive_clr_c.py）：真假两记同时重投同一死信，正文被互相抹掉，抹红。

页序：头页 test_redrive_clr_a.py → 二页 test_redrive_clr_b.py → 本页。
复现夹具：fixtures/重投复现样例.json。
"""
import os
import tempfile
import threading
import uuid
from pathlib import Path

os.environ.setdefault("数据目录", tempfile.mkdtemp())
os.environ.setdefault("夹具目录", str(Path(__file__).resolve().parents[2] / "fixtures"))

from app import seed
from app.services import 入队, 投递, 死信, 签名目录


def setup_module():
    seed.初始化库()


def _造死信(载荷: str) -> str:
    ev = 入队.建事件({
        "事件号": f"EVT-race-{uuid.uuid4().hex[:8]}",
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


def test_双路并发重投_正文不被互抹():
    原载荷 = "原载荷-并发-丙"
    eid = _造死信(原载荷)
    闸 = threading.Barrier(2)
    结果, 错误 = [], []

    def 一路():
        闸.wait()
        try:
            结果.append(死信.重投(eid))
        except Exception as e:  # noqa: BLE001 - 争用方允许报"已处置"
            错误.append(e)

    ts = [threading.Thread(target=一路) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=10)

    assert len(结果) + len(错误) == 2, "两路都要有回音"
    assert len(结果) == 1, "同一死信只允许一路重投成功"
    assert all(isinstance(e, ValueError) for e in 错误), "争用方应报'死信已处置'"
    assert 结果[0].get("状态") == "成功"
    assert 结果[0].get("原载荷") == 原载荷
    assert 结果[0].get("发出正文") == 原载荷

    一条 = 签名目录.事件一条(eid)
    assert 一条["载荷摘要"] == 原载荷, "并发重投把正文抹空了"
    assert 一条["原载荷"] == 原载荷
    assert 一条["发出正文"] == 原载荷
    assert 一条["账实一致"] is True
    成功 = [a for a in 一条["尝试"] if a["状态"] == "成功"]
    assert len(成功) == 1, f"应只留一条成功尝试，实际 {len(成功)}"
    assert all(a["载荷摘要"] == 原载荷 for a in 成功), "成功尝试的正文与原载荷不符"
    assert not [a for a in 一条["尝试"] if a["状态"] == "成功" and not a["载荷摘要"]], "仍有空正文成功"
