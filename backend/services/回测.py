"""回测批调度与权益曲线写入（版次裁决钉在策略侧，开批当场验匣）。"""
from __future__ import annotations

import json
import random
from datetime import datetime

from app.config import Config
from app.db import row_to_dict, rows_to_list

from services import 品种 as sym_svc
from services import 策略 as strat_svc


def _batch_code() -> str:
    return "BT" + datetime.now().strftime("%Y%m%d%H%M%S") + str(random.randint(100, 999))


def list_batches(conn) -> list[dict]:
    cur = conn.execute(
        """SELECT b.id, b.批次号, b.策略_id, b.品种_id, b.起始资金, b.结束资金,
                  b.状态, b.胜率, b.最大回撤, b.版次, b.参数指纹, b.拒因, b.运行时刻,
                  s.名称 AS 策略名, p.代码 AS 品种代码
           FROM 回测批次 b
           JOIN 策略 s ON s.id = b.策略_id
           JOIN 品种 p ON p.id = b.品种_id
           ORDER BY b.id DESC"""
    )
    return rows_to_list(cur)


def get_batch(conn, batch_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM 回测批次 WHERE id=?", (batch_id,)).fetchone()
    return row_to_dict(row)


def run_backtest_batch(
    conn,
    strategy_id: int,
    symbol_id: int,
    capital: float | None = None,
    expect_version: int | None = None,
) -> dict:
    strat = strat_svc.get_strategy(conn, strategy_id)
    sym = sym_svc.get_symbol(conn, symbol_id)
    if not strat or not sym:
        return {"ok": False, "error": "策略或品种不存在"}
    current = strat_svc.current_version(conn, strategy_id)
    start_cap = float(capital or Config.DEFAULT_CAPITAL)
    if expect_version is not None and int(expect_version) != current["版次"]:
        # 开闸裁决：提交版次与现行匣不符，当场拒回并留痕参拒因
        reason = (
            f"参数版次已切换：提交版次v{int(expect_version)}，"
            f"现行版次v{current['版次']}，请刷新策略册后重试"
        )
        code = _batch_code()
        conn.execute(
            """INSERT INTO 回测批次 (批次号, 策略_id, 品种_id, 起始资金, 状态,
                                    版次, 参数指纹, 参数快照, 拒因)
               VALUES (?,?,?,?, '已拒绝', ?,?,?,?)""",
            (
                code,
                strategy_id,
                symbol_id,
                start_cap,
                current["版次"],
                current["参数指纹"],
                current["参数快照"],
                reason,
            ),
        )
        return {
            "ok": False,
            "error": reason,
            "拒因": reason,
            "提交版次": int(expect_version),
            "现行版次": current["版次"],
            "参数指纹": current["参数指纹"],
            "batch_code": code,
        }
    bars = sym_svc.list_klines(conn, symbol_id, limit=200)
    if len(bars) < 10:
        return {"ok": False, "error": "K线样本不足，请先装载品种"}
    code = _batch_code()
    # 现行批只读新版匣指纹：参数快照与版次同票入批
    snapshot = current["参数快照"]
    conn.execute(
        """INSERT INTO 回测批次 (批次号, 策略_id, 品种_id, 起始资金, 状态,
                                版次, 参数指纹, 参数快照)
           VALUES (?,?,?,?, '运行中', ?,?,?)""",
        (code, strategy_id, symbol_id, start_cap, current["版次"], current["参数指纹"], snapshot),
    )
    bid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    equity = start_cap
    peak = start_cap
    max_dd = 0.0
    wins = 0
    trades = 0
    params = json.loads(snapshot or "{}")
    fast = int(params.get("fast", 5))
    slow = int(params.get("slow", 20))
    closes = [b["收"] for b in bars]
    for i in range(len(closes)):
        if i >= slow and i > 0:
            ma_f = sum(closes[i - fast : i]) / fast
            ma_s = sum(closes[i - slow : i]) / slow
            signal = 1 if ma_f > ma_s else -1
            ret = (closes[i] - closes[i - 1]) / closes[i - 1] * signal
            equity *= 1 + ret * 0.35
            trades += 1
            if ret > 0:
                wins += 1
        peak = max(peak, equity)
        dd = (peak - equity) / peak if peak else 0
        max_dd = max(max_dd, dd)
        conn.execute(
            """INSERT INTO 权益点 (回测批次_id, 序号, 时间, 净值, 持仓市值)
               VALUES (?,?,?,?,?)""",
            (bid, i + 1, bars[i]["时间"], round(equity, 2), round(equity * 0.3, 2)),
        )
    win_rate = (wins / trades) if trades else 0
    conn.execute(
        """UPDATE 回测批次 SET 结束资金=?, 状态='完成', 胜率=?, 最大回撤=? WHERE id=?""",
        (round(equity, 2), round(win_rate, 4), round(max_dd, 4), bid),
    )
    return {
        "ok": True,
        "batch_id": bid,
        "batch_code": code,
        "start_capital": start_cap,
        "end_capital": round(equity, 2),
        "win_rate": round(win_rate, 4),
        "max_drawdown": round(max_dd, 4),
        "版次": current["版次"],
        "参数指纹": current["参数指纹"],
    }


def batch_equity_curve(conn, batch_id: int) -> list[dict]:
    cur = conn.execute(
        """SELECT 序号, 时间, 净值, 持仓市值 FROM 权益点
           WHERE 回测批次_id=? ORDER BY 序号""",
        (batch_id,),
    )
    return rows_to_list(cur)
