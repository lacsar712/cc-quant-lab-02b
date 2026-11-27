# -*- coding: utf-8 -*-
"""失败测乙：说明把旧参影误标新版齐套——版次册新旧分轨，指纹不得错挂。"""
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


async def _strategy_by_name(client, name):
    resp = await client.get("/api/strategies")
    for it in (await resp.get_json()).get("items") or []:
        if it["名称"] == name:
            return it
    raise AssertionError(f"种子策略不存在: {name}")


async def test_old_shadow_archived_not_mislabeled(client):
    await _login(client)
    case = _accident()
    fp_old = _fp(case["旧版参数"])
    fp_new = _fp(case["新版参数"])
    strat = await _strategy_by_name(client, case["策略名"])
    # 开闸当下：现行匣指纹须与旧参一致
    assert strat["参数指纹"] == fp_old
    assert strat["现行版次"] == case["旧版次"]
    put = await client.put(
        f"/api/strategies/{strat['id']}", json={"params": case["新版参数"]}
    )
    assert put.status_code == 200
    # 版次册：新旧分册存放，读写禁止串页
    vers = await client.get(f"/api/strategies/{strat['id']}/versions")
    assert vers.status_code == 200
    items = (await vers.get_json()).get("items") or []
    live = [v for v in items if v["状态"] == "现行"]
    archived = [v for v in items if v["状态"] == "归档"]
    # 现行唯一且只挂新参指纹
    assert len(live) == 1
    assert live[0]["版次"] == case["新版次"]
    assert live[0]["参数指纹"] == fp_new
    assert json.loads(live[0]["参数快照"]) == case["新版参数"]
    # 旧参影沉归档轨：不得误标新版齐套
    assert archived, "旧参影未沉归档轨"
    assert all(v["参数指纹"] != fp_new for v in archived)
    old_shadow = [v for v in archived if v["参数指纹"] == fp_old]
    assert old_shadow, "旧参影指纹未按旧参落档"
    assert all(json.loads(v["参数快照"]) == case["旧版参数"] for v in old_shadow)
    # 策略册详情：现行版次与指纹须为新版，甲乙口径不得互换
    detail = await _strategy_by_name(client, case["策略名"])
    assert detail["现行版次"] == case["新版次"]
    assert detail["参数指纹"] == fp_new
    assert detail["参数对象"] == case["新版参数"]
