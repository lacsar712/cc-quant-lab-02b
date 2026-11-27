"""策略参数匣登记与维护（版次册钉死写口）。"""
from __future__ import annotations

import json

from app.db import param_fingerprint, row_to_dict, rows_to_list

_VERSION_JOIN = """
    LEFT JOIN 策略版次 v ON v.策略_id = s.id AND v.状态 = '现行'
"""


def _annotate(item: dict) -> dict:
    try:
        item["参数对象"] = json.loads(item.pop("参数匣", "{}"))
    except json.JSONDecodeError:
        item["参数对象"] = {}
    return item


def list_strategies(conn) -> list[dict]:
    cur = conn.execute(
        f"""SELECT s.id, s.名称, s.说明, s.参数匣, s.状态, s.创建者, s.更新时间,
                   v.版次 AS 现行版次, v.参数指纹 AS 参数指纹
            FROM 策略 s {_VERSION_JOIN} ORDER BY s.id"""
    )
    return [_annotate(it) for it in rows_to_list(cur)]


def get_strategy(conn, sid: int) -> dict | None:
    row = conn.execute(
        f"""SELECT s.*, v.版次 AS 现行版次, v.参数指纹 AS 参数指纹
            FROM 策略 s {_VERSION_JOIN} WHERE s.id=?""",
        (sid,),
    ).fetchone()
    if not row:
        return None
    return _annotate({k: row[k] for k in row.keys()})


def seal_version(conn, sid: int, params: dict, status: str = "现行") -> dict:
    """封印新版次：旧参影沉归档轨，新版次挂锁参指纹（同票双写）。"""
    if status == "现行":
        conn.execute(
            "UPDATE 策略版次 SET 状态='归档' WHERE 策略_id=? AND 状态='现行'",
            (sid,),
        )
    row = conn.execute(
        "SELECT COALESCE(MAX(版次), 0) + 1 AS v FROM 策略版次 WHERE 策略_id=?",
        (sid,),
    ).fetchone()
    ver = int(row["v"])
    payload = json.dumps(params or {}, ensure_ascii=False)
    fp = param_fingerprint(params)
    conn.execute(
        """INSERT INTO 策略版次 (策略_id, 版次, 参数快照, 参数指纹, 状态)
           VALUES (?,?,?,?,?)""",
        (sid, ver, payload, fp, status),
    )
    return {"策略_id": sid, "版次": ver, "参数快照": payload, "参数指纹": fp, "状态": status}


def current_version(conn, sid: int) -> dict | None:
    """现行版次匣：开批只读此轨；缺册时以现行参数匣当场封印 v1。"""
    row = conn.execute(
        """SELECT * FROM 策略版次 WHERE 策略_id=? AND 状态='现行'
           ORDER BY 版次 DESC LIMIT 1""",
        (sid,),
    ).fetchone()
    if row:
        return row_to_dict(row)
    strat = get_strategy(conn, sid)
    if not strat:
        return None
    return seal_version(conn, sid, strat["参数对象"])


def list_versions(conn, sid: int) -> list[dict]:
    cur = conn.execute(
        """SELECT id, 策略_id, 版次, 参数快照, 参数指纹, 状态, 创建时间
           FROM 策略版次 WHERE 策略_id=? ORDER BY 版次 DESC""",
        (sid,),
    )
    return rows_to_list(cur)


def register_strategy(conn, name: str, note: str, params: dict, status: str = "草稿") -> dict:
    payload = json.dumps(params or {}, ensure_ascii=False)
    conn.execute(
        """INSERT INTO 策略 (名称, 说明, 参数匣, 状态) VALUES (?,?,?,?)""",
        (name.strip(), (note or "").strip(), payload, status),
    )
    sid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    seal_version(conn, sid, params)
    return get_strategy(conn, sid)


def update_strategy_box(conn, sid: int, params: dict, status: str | None = None) -> dict | None:
    item = get_strategy(conn, sid)
    if not item:
        return None
    # 切流锁版次匣：先封新版次（旧影归档），再双写现行参数匣，同票提交
    seal_version(conn, sid, params)
    payload = json.dumps(params or {}, ensure_ascii=False)
    if status:
        conn.execute(
            "UPDATE 策略 SET 参数匣=?, 状态=?, 更新时间=datetime('now') WHERE id=?",
            (payload, status, sid),
        )
    else:
        conn.execute(
            "UPDATE 策略 SET 参数匣=?, 更新时间=datetime('now') WHERE id=?",
            (payload, sid),
        )
    return get_strategy(conn, sid)
