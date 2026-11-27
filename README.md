# 衡尺盘模拟研究台（cc-quant-lab）

离线量化交易研究产品线，不接真实交易所 API。

## 技术栈

- 后端：Quart + Hypercorn（ASGI）
- 前端：`frontend/` 目录 Vue 3 CDN 单页，Hash 路由，视图模块在 `frontend/js/pages/`
- 端口：**8800**
- 登录：**admin** / **123456**（Cookie：`hengchi_session`）

## 主链

1. 装载品种与 K 线样本  
2. 登记策略参数匣  
3. 跑回测批（权益点入库）  
4. 仿真开平仓  
5. 风控尺拦截超额  
6. 盈亏日结  

## 本地运行

```bash
cd backend
pip install -r requirements.txt
hypercorn app.main:app --bind 0.0.0.0:8800
```

浏览器打开 http://127.0.0.1:8800/login

## Docker

```bash
docker compose up --build
```

## 参数版次钉死（quant-02）

- 策略改参即封新版次：旧参影沉 `策略版次` 归档轨，现行匣只挂新版锁参指纹，新旧分册不串页。
- 开批当场验匣：请求带 `版次`，与现行版次不符即 400 拒回并留痕（`回测批次.拒因`，状态 `已拒绝`）；受理批同票写入版次、参数指纹与参数快照。
- 策略列表、批列表与批详情均展示版次与参数指纹；`GET /api/strategies/<id>/versions` 可查版次册。

## 测试

```bash
cd backend
pip install -r requirements.txt
pytest ../tests -q
```