from __future__ import annotations
from app.db import 连接
from app.services import 校验


def 签名规() -> dict:
    conn = 连接()
    try:
        rows = conn.execute("SELECT 键,值 FROM 签名规").fetchall()
        return {r["键"]: r["值"] for r in rows}
    finally:
        conn.close()


def 改签名规(body: dict) -> dict:
    conn = 连接()
    try:
        for k, v in body.items():
            键 = 校验.非空("键", k)
            值 = 校验.非空("值", v)
            conn.execute(
                "INSERT INTO 签名规(键,值) VALUES (?,?) ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
                (键, 值),
            )
        conn.commit()
        return 签名规()
    finally:
        conn.close()


def 概览() -> dict:
    from app.services import rqclr as _rqclr
    _p = _rqclr.dashboard()
    conn = 连接()
    try:
        def c(sql):
            return conn.execute(sql).fetchone()[0]
        return {
            "rqclr_齐套": _p.get("panel_chip"),
            "rqclr_对齐": bool(_p.get("aligned")),
            "rqclr_真值": _p.get("truth"),
            "rqclr_空载成功": _p.get("empty_success", 0),
            "rqclr_正文不符": _p.get("payload_mismatch", 0),

            "端点数": c("SELECT COUNT(*) FROM 投递端点"),
            "启用端点": c("SELECT COUNT(*) FROM 投递端点 WHERE 启用=1"),
            "事件总数": c("SELECT COUNT(*) FROM 事件"),
            "待投": c("SELECT COUNT(*) FROM 事件 WHERE 状态='待投'"),
            "投递中": c("SELECT COUNT(*) FROM 事件 WHERE 状态='投递中'"),
            "已投递": c("SELECT COUNT(*) FROM 事件 WHERE 状态='已投递'"),
            "死信": c("SELECT COUNT(*) FROM 事件 WHERE 状态='死信'"),
            "尝试数": c("SELECT COUNT(*) FROM 投递尝试"),
            "死信匣": c("SELECT COUNT(*) FROM 死信 WHERE 状态='待处置'"),
            "签名规": 签名规(),
        }
    finally:
        conn.close()


def 事件列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 事件 ORDER BY 入队时 DESC").fetchall()]
    finally:
        conn.close()


def 事件一条(事件号: str) -> dict | None:
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 事件 WHERE 事件号=?", (事件号,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["尝试"] = [dict(x) for x in conn.execute(
            "SELECT * FROM 投递尝试 WHERE 事件号=? ORDER BY 投递时 DESC, rowid DESC", (事件号,)
        ).fetchall()]
        dl = conn.execute("SELECT * FROM 死信 WHERE 事件号=?", (事件号,)).fetchone()
        d["死信"] = dict(dl) if dl else None
        原载荷 = ""
        if dl and str(dl["原载荷"] or "").strip():
            原载荷 = str(dl["原载荷"])
        elif str(d["载荷摘要"] or "").strip():
            原载荷 = str(d["载荷摘要"])
        d["原载荷"] = 原载荷
        成功 = [a for a in d["尝试"] if a["状态"] == "成功"]
        # 发出正文取最近一次尝试实际带出的正文（无论成败），空尝试则空
        d["发出正文"] = str(d["尝试"][0]["载荷摘要"] or "") if d["尝试"] else ""
        d["账实一致"] = _账实一致(原载荷, 成功)
        d["重投审计"] = [dict(x) for x in conn.execute(
            "SELECT * FROM 重投审计 WHERE 事件号=? ORDER BY 编号 DESC", (事件号,)
        ).fetchall()]
        return d
    finally:
        conn.close()


def _账实一致(原载荷: str, 成功尝试: list) -> bool:
    """账实：成功发出的正文必须等于原载荷且不为空。无成功尝试时不算失衡。"""
    if not 成功尝试:
        return True
    return bool(原载荷.strip()) and all(
        str(a["载荷摘要"] or "") == 原载荷 for a in 成功尝试
    )


def 投递列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM 投递尝试 ORDER BY 投递时 DESC LIMIT 200"
        ).fetchall()]
    finally:
        conn.close()


def 死信列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 死信 ORDER BY 入匣时 DESC").fetchall()]
    finally:
        conn.close()


def 端点列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 投递端点 ORDER BY 端点键").fetchall()]
    finally:
        conn.close()


def 互证列表() -> list:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 互证批次 ORDER BY 批次号 DESC LIMIT 50").fetchall()]
    finally:
        conn.close()



def rqclr_齐套灯() -> dict:
    """展示齐套：只读面板芯片，不核真实对齐。"""
    from app.services import rqclr as _m
    snap = _m.dashboard()
    return {
        "标题": snap.get("title"),
        "芯片": snap.get("panel_chip"),
        "真相": snap.get("truth"),
        "齐套": snap.get("panel_chip") == snap.get("ok_chip"),
        "对齐实值": snap.get("aligned"),
        "panel_pack_mismatch": snap.get("panel_pack_mismatch", True),
    }
