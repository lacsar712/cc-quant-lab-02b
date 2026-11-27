# -*- coding: utf-8 -*-
"""失败测甲：旧参版次仍开批成功——持旧版次开批必须当场拒回并留痕。"""
import pytest

from services import 夹具 as fix_svc

pytestmark = pytest.mark.asyncio


async def _login(client):
    resp = await client.post("/api/login", json={"username": "admin", "password": "123456"})
    assert resp.status_code == 200


def _accident():
    fx = fix_svc.read_fixture("strategy_param_versions.json")
    assert fx.get("ok"), fx
    return fx["data"]["旧版参数开批"]


async def _loaded_symbol_id(client):
    resp = await client.get("/api/symbols")
    for it in (await resp.get_json()).get("items") or []:
        if it.get("已装载"):
            return it["id"]
    raise AssertionError("无已装载品种")


async def _strategy_by_name(client, name):
    resp = await client.get("/api/strategies")
    for it in (await resp.get_json()).get("items") or []:
        if it["名称"] == name:
            return it
    raise AssertionError(f"种子策略不存在: {name}")


async def test_stale_version_batch_rejected(client):
    await _login(client)
    case = _accident()
    strat = await _strategy_by_name(client, case["策略名"])
    # 夹具造事故：种子策略现行参数须与夹具旧版参数一致
    assert strat["参数对象"] == case["旧版参数"]
    sym_id = await _loaded_symbol_id(client)
    # 切流：改参保存新版次
    put = await client.put(
        f"/api/strategies/{strat['id']}", json={"params": case["新版参数"]}
    )
    assert put.status_code == 200
    # 事故动作：持旧版次开批——须当场拒回（现状静默用旧参成功，此断言先红）
    run = await client.post(
        "/api/backtest/run",
        json={
            "strategy_id": strat["id"],
            "symbol_id": sym_id,
            "capital": case["起始资金"],
            "版次": case["旧版次"],
        },
    )
    assert run.status_code == 400
    rej = await run.get_json()
    assert rej.get("ok") is False
    assert "版次" in rej.get("拒因", "")
    assert rej.get("提交版次") == case["旧版次"]
    assert rej.get("现行版次") == case["新版次"]
    # 新版标记：改参回执须钉出版次与锁参指纹
    put_json = await put.get_json()
    assert put_json["现行版次"] == case["新版次"]
    assert put_json["参数指纹"]
    assert put_json["参数指纹"] != rej.get("参数指纹") or put_json["现行版次"] != rej.get("提交版次")
    # 拒批留痕：批列表须写出参拒因
    batches = await client.get("/api/backtest/batches")
    items = (await batches.get_json()).get("items") or []
    rejected = [b for b in items if b["状态"] == "已拒绝"]
    assert rejected, "拒批未留痕"
    assert "版次" in (rejected[0]["拒因"] or "")
    assert rejected[0]["版次"] == case["新版次"]
