from __future__ import annotations
from app.db import 连接
from app.services.时间 import 此刻
from app.services import 投递


def 作废(事件号: str, 原因: str = "人工作废") -> dict:
    t = 此刻()
    conn = 连接()
    try:
        dl = conn.execute("SELECT * FROM 死信 WHERE 事件号=?", (事件号,)).fetchone()
        if not dl:
            raise ValueError("不在死信匣")
        if dl["状态"] != "待处置":
            raise ValueError("死信已处置")
        conn.execute("UPDATE 死信 SET 状态=? WHERE 事件号=?", ("已作废", 事件号))
        conn.execute("UPDATE 事件 SET 状态=?, 更新时=? WHERE 事件号=?", ("已作废", t, 事件号))
        conn.execute("INSERT INTO 操作留痕(时刻,操作,事件号,详情) VALUES (?,?,?,?)",
                     (t, "死信作废", 事件号, 原因))
        conn.commit()
        return dict(conn.execute("SELECT * FROM 死信 WHERE 事件号=?", (事件号,)).fetchone())
    finally:
        conn.close()


def 重投(事件号: str) -> dict:
    """死信重投：保留原载荷，带回原文发出，不得抹空正文。

    竞态：以「待处置 → 已重投」的条件更新做闸，双路并发只有一路能过闸。
    """
    t = 此刻()
    conn = 连接()
    try:
        dl = conn.execute("SELECT * FROM 死信 WHERE 事件号=?", (事件号,)).fetchone()
        if not dl:
            raise ValueError("不在死信匣")
        if dl["状态"] != "待处置":
            raise ValueError("死信已处置")
        ev = conn.execute("SELECT * FROM 事件 WHERE 事件号=?", (事件号,)).fetchone()
        if not ev:
            raise ValueError("无此事件")
        原载荷 = str(dl["原载荷"] or "").strip() or str(ev["载荷摘要"] or "").strip()
        if not 原载荷:
            conn.execute("INSERT INTO 重投审计(时刻,事件号,原载荷,发出正文,结论,详情)"
                         " VALUES (?,?,?,?,?,?)", (t, 事件号, "", "", "拒绝", "空正文"))
            conn.execute("INSERT INTO 操作留痕(时刻,操作,事件号,详情) VALUES (?,?,?,?)",
                         (t, "死信重投拒绝", 事件号, "空正文"))
            conn.commit()
            raise ValueError("死信原载荷为空，拒绝以空正文重投")
        # 条件更新做闸：抢占失败方视为已处置
        占 = conn.execute(
            "UPDATE 死信 SET 状态=?, 原载荷=? WHERE 事件号=? AND 状态='待处置'",
            ("已重投", 原载荷, 事件号),
        )
        if 占.rowcount != 1:
            conn.rollback()
            raise ValueError("死信已处置")
        conn.execute("UPDATE 事件 SET 状态=?, 更新时=?, 载荷摘要=? WHERE 事件号=?",
                     ("待投", t, 原载荷, 事件号))
        conn.execute("INSERT INTO 操作留痕(时刻,操作,事件号,详情) VALUES (?,?,?,?)",
                     (t, "死信重投", 事件号, f"回待投，带原载荷{原载荷}"))
        conn.commit()
    finally:
        conn.close()
    from app.services.重试 import 发出重投
    try:
        结果 = 发出重投(事件号, 原载荷=原载荷)
    except ValueError as e:
        _记重投审计(事件号, 原载荷, {"状态": "失败", "说明": str(e)})
        raise
    _记重投审计(事件号, 原载荷, 结果)
    return {**结果, "原载荷": 原载荷, "发出正文": 结果.get("发出正文", 原载荷)}


def _记重投审计(事件号: str, 原载荷: str, 结果: dict) -> None:
    conn = 连接()
    try:
        发出正文 = str(结果.get("发出正文") or "")
        结论 = "成功" if 结果.get("状态") == "成功" else "失败"
        if 结论 == "成功" and not 发出正文.strip():
            结论 = "拒绝"
        conn.execute("INSERT INTO 重投审计(时刻,事件号,原载荷,发出正文,结论,详情)"
                     " VALUES (?,?,?,?,?,?)",
                     (此刻(), 事件号, 原载荷, 发出正文, 结论, str(结果.get("尝试号") or "")))
        conn.commit()
    finally:
        conn.close()


def 列表():
    from app.services import 签名目录
    return 签名目录.死信列表()
