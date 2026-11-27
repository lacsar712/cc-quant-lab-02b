# -*- coding: utf-8 -*-
"""争用失败测：改参与开批并发双成功——版次锁下不得两路齐放。"""
import asyncio
import hashlib
import json

import pytest

from services import 夹具 as fix_svc

pytestmark = pytest.mark.asyncio


def _fp(params: dict) -> str:
    canon = json.dumps(params, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()[:16]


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


async def test_concurrent_edit_and_run_no_double_success(client):
    await _login(client)
    case = _accident()
    strat = await _strategy_by_name(client, case["策略名"])
    sym_id = await _loaded_symbol_id(client)
    # 争用：改参切流与持旧版次开批并发顶版次锁
    put_resp, run_resp = await asyncio.gather(
        client.put(f"/api/strategies/{strat['id']}", json={"params": case["新版参数"]}),
        client.post(
            "/api/backtest/run",
            json={
                "strategy_id": strat["id"],
                "symbol_id": sym_id,
                "capital": case["起始资金"],
                "版次": case["旧版次"],
            },
        ),
    )
    assert put_resp.status_code == 200
    run_json = await run_resp.get_json()
    if run_resp.status_code == 200:
        # 开批先于切流落地：须钉死所用版次与锁参指纹，不得匿名用参
        assert run_json.get("ok") is True
        assert run_json.get("版次") == case["旧版次"]
        assert run_json.get("参数指纹") == _fp(case["旧版参数"])
    else:
        # 切流先落地：旧版次开批当场拒回，禁双成功
        assert run_resp.status_code == 400
        assert run_json.get("ok") is False
        assert "版次" in run_json.get("拒因", "")
        assert run_json.get("现行版次") == case["新版次"]
    # 终态对账：现行版次唯一且为新版，旧参影归档
    vers = await client.get(f"/api/strategies/{strat['id']}/versions")
    assert vers.status_code == 200
    items = (await vers.get_json()).get("items") or []
    live = [v for v in items if v["状态"] == "现行"]
    assert len(live) == 1
    assert live[0]["版次"] == case["新版次"]
    assert live[0]["参数指纹"] == _fp(case["新版参数"])
    assert any(v["状态"] == "归档" for v in items)
