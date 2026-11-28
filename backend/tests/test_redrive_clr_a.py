"""失败测甲（test_redrive_clr_a.py）：重投后正文变空仍记成功，空红。

复现夹具：fixtures/重投复现样例.json —— 夹具键死信重投抹空正文。
见红留文：先跑本文件，确认红，再改死信重投与重试发送。
禁止无复现就只归零次数。

头页另记：test_redrive_clr_b.py（详情卡片对账）
二页另记：test_redrive_clr_c.py（空正文影子与两路并发）
"""
import os
import tempfile
import uuid
from pathlib import Path

os.environ.setdefault("数据目录", tempfile.mkdtemp())
os.environ.setdefault("夹具目录", str(Path(__file__).resolve().parents[2] / "fixtures"))

from app import seed
from app.services import 入队, 投递, 死信, 夹具, 签名目录


def setup_module():
    seed.初始化库()


def _造死信(载荷: str, 事件类型: str = "sync.fail") -> str:
    ev = 入队.建事件({
        "事件号": f"EVT-redrive-{uuid.uuid4().hex[:8]}",
        "事件类型": 事件类型,
        "端点键": "ep-billing",
        "载荷摘要": 载荷,
    })
    eid = ev["事件号"]
    last = None
    for _ in range(6):
        last = 投递.投递一次(eid, 强制失败=True)
        if last.get("事件状态") == "死信":
            break
    assert last and last.get("事件状态") == "死信", "夹具没能把事件推进死信匣"
    return eid


def test_复现夹具_重投必须带走原载荷():
    体 = 夹具.读取("重投复现样例")
    item = dict(体["事件"][0])
    原载荷 = item["载荷摘要"]
    eid = _造死信(原载荷, item["事件类型"])

    # 死信匣账册应留存原文
    匣 = {r["事件号"]: r for r in 死信.列表()}
    assert eid in 匣
    assert 匣[eid].get("原载荷") == 原载荷, "死信账册没有收住原载荷"

    重投结果 = 死信.重投(eid)
    assert 重投结果.get("状态") == "成功", "重投应发出原载荷并成功"

    一条 = 签名目录.事件一条(eid)
    assert 一条["载荷摘要"] == 原载荷, "重投后事件正文被抹空"
    assert 一条["载荷摘要"].strip() != "", "空正文不能算成功重投"

    成功尝试 = [a for a in 一条["尝试"] if a["状态"] == "成功"]
    assert 成功尝试, "重投没有留下成功尝试"
    正文 = 成功尝试[0].get("载荷摘要")
    assert 正文 == 原载荷, "发出正文与原载荷对不上"
    assert 正文 and 正文.strip() != "", "发出去的是空正文"


def test_重投审计账册留存原文与发出正文():
    eid = _造死信("原载荷-审计-002")
    死信.重投(eid)
    一条 = 签名目录.事件一条(eid)
    assert 一条.get("原载荷") == "原载荷-审计-002"
    assert 一条.get("发出正文") == "原载荷-审计-002"
    assert 一条.get("账实一致") is True
