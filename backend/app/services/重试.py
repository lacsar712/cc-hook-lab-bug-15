from __future__ import annotations
from app.db import 连接
from app.services import 投递, 签名目录
from app.services.时间 import 此刻


def 批量重试待投(限制: int = 20) -> dict:
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT 事件号 FROM 事件 WHERE 状态 IN ('待投','投递中') ORDER BY 入队时 LIMIT ?",
            (限制,),
        ).fetchall()
    finally:
        conn.close()
    outs = []
    for r in rows:
        try:
            outs.append(投递.投递一次(r["事件号"]))
        except ValueError as e:
            outs.append({"事件号": r["事件号"], "错误": str(e)})
    return {"条数": len(outs), "结果": outs, "签名规": 签名目录.签名规()}


def 发出重投(事件号: str, 原载荷: str | None = None) -> dict:
    """按死信账册留存的原载荷重投。

    口径：重投必须带着原载荷而不是空正文。若账册原载荷与事件正文同时为空，
    拒发并留痕，不得以空正文冒充成功重投。
    """
    conn = 连接()
    try:
        ev = conn.execute("SELECT 载荷摘要 FROM 事件 WHERE 事件号=?", (事件号,)).fetchone()
        事件正文 = "" if ev is None else str(ev["载荷摘要"] or "")
        if 原载荷 is None:
            dl = conn.execute("SELECT 原载荷 FROM 死信 WHERE 事件号=?", (事件号,)).fetchone()
            原载荷 = "" if dl is None else str(dl["原载荷"] or "")
        正文 = 原载荷.strip() or 事件正文.strip()
        if not 正文:
            conn.execute("INSERT INTO 操作留痕(时刻,操作,事件号,详情) VALUES (?,?,?,?)",
                         (此刻(), "死信重投拒绝", 事件号, "空正文"))
            conn.execute("UPDATE 事件 SET 状态=? WHERE 事件号=?", ("死信", 事件号))
            conn.execute("UPDATE 死信 SET 状态=? WHERE 事件号=?", ("待处置", 事件号))
            conn.commit()
            raise ValueError("死信原载荷为空，拒绝以空正文重投")
        # 以原载荷为准回填事件正文，杜绝空载发出
        if 事件正文 != 正文:
            conn.execute("UPDATE 事件 SET 载荷摘要=? WHERE 事件号=?", (正文, 事件号))
        conn.execute(
            "UPDATE 死信 SET 原载荷=?, 状态=CASE WHEN 状态='待处置' THEN '已重投' ELSE 状态 END"
            " WHERE 事件号=?",
            (正文, 事件号),
        )
        conn.execute("UPDATE 事件 SET 状态=?, 更新时=? WHERE 事件号=? AND 状态='死信'",
                     ("待投", 此刻(), 事件号))
        conn.commit()
    finally:
        conn.close()
    return 投递.投递一次(事件号)
