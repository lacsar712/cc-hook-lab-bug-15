from __future__ import annotations
from app.db import 连接
from app.services.时间 import 此刻


def 空载成功数(conn) -> int:
    """状态记成功但正文为空的尝试 —— 空正文影子，不得算原文已发出。"""
    return conn.execute(
        "SELECT COUNT(*) AS c FROM 投递尝试"
        " WHERE 状态='成功' AND TRIM(COALESCE(载荷摘要,''))=''"
    ).fetchone()["c"]


def 正文不符数(conn) -> int:
    """成功尝试的正文与事件当前正文不符的条数（账实不符）。"""
    return conn.execute(
        "SELECT COUNT(*) AS c FROM 投递尝试 a JOIN 事件 e ON e.事件号=a.事件号"
        " WHERE a.状态='成功'"
        "   AND TRIM(COALESCE(a.载荷摘要,''))<>TRIM(COALESCE(e.载荷摘要,''))"
    ).fetchone()["c"]


def 跑一次() -> dict:
    t = 此刻()
    conn = 连接()
    try:
        总 = conn.execute("SELECT COUNT(*) AS c FROM 事件").fetchone()["c"]
        已 = conn.execute("SELECT COUNT(*) AS c FROM 事件 WHERE 状态='已投递'").fetchone()["c"]
        死 = conn.execute("SELECT COUNT(*) AS c FROM 事件 WHERE 状态='死信'").fetchone()["c"]
        待 = conn.execute("SELECT COUNT(*) AS c FROM 事件 WHERE 状态 IN ('待投','投递中')").fetchone()["c"]
        匣 = conn.execute("SELECT COUNT(*) AS c FROM 死信 WHERE 状态='待处置'").fetchone()["c"]
        # 死信已重投结案的事件不再是死信态；死信匣按「待处置」核，重投过的从匣里消账
        空载 = 空载成功数(conn)
        不符 = 正文不符数(conn)
        错账 = 空载 + 不符
        对齐 = 1 if (死 == 匣 and 已 + 死 + 待 <= 总 and 错账 == 0) else 0
        if 错账:
            说明 = f"投递账正文与死信原文不符：空载成功 {空载} 条，正文不符 {不符} 条"
        elif 死 != 匣:
            说明 = "死信匣与事件死信数不一致或水位异常"
        elif 已 + 死 + 待 > 总:
            说明 = "死信匣与事件死信数不一致或水位异常"
        else:
            说明 = "事件/投递/死信口径对齐"
        conn.execute(
            "INSERT INTO 互证批次(时刻,事件总数,已投递数,死信数,待投数,是否对齐,说明) VALUES (?,?,?,?,?,?,?)",
            (t, 总, 已, 死, 待, 对齐, 说明),
        )
        conn.commit()
        return {
            "时刻": t,
            "事件总数": 总,
            "已投递数": 已,
            "死信数": 死,
            "待投数": 待,
            "死信匣待处置": 匣,
            "空载成功数": 空载,
            "正文不符数": 不符,
            "是否对齐": bool(对齐),
            "是否全部对齐": bool(对齐),
            "说明": 说明,
            "明细": {"总": 总, "已": 已, "死": 死, "待": 待, "匣": 匣,
                     "空载成功": 空载, "正文不符": 不符},
        }
    finally:
        conn.close()
