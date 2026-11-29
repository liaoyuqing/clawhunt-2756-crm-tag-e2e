# 会员空间平台 · 闭环一：批量打标签与组合筛选（端到端用例）

会员企业工作台 `/crm/companies` 的完整实现与端到端用例：按标签字典批量打标、按标签组合筛选、
企业时间线留痕、标签停用后从打标入口消失但历史仍然可查。工程可直接运行，用例由 Playwright 驱动真实浏览器、
真实后端与真实数据库，不使用页面桩。

## 1. 需求映射

| 需求条目 | 实现位置 | 验收证据 |
| --- | --- | --- |
| 标签字典 v1：产业方向 / 需求类型 / 资源能力，各 3 个标签 | `backend/app/seed.py`（`TAG_GROUPS`） | `tests/test_api_contract.py::test_seed_baseline_is_complete` |
| 20 家会员企业，可重跑幂等 | `backend/app/seed.py`（`COMPANIES`、`seed()`） | 同上；`python -m app.cli seed` 重复执行不产生重复行 |
| 批量打标 | `POST /api/crm/companies/tags/bulk`；页面工具栏「批量打标」 | `docs/screenshots/01-filter.png` |
| 组合筛选（多标签 AND + 关键词） | `GET /api/crm/companies?tags=&q=`；`backend/app/service.py::filter_companies` | `docs/screenshots/01-filter.png` |
| 移除单个企业标签 | `DELETE /api/crm/companies/{id}/tags/{tag_id}`；表格标签上的关闭按钮 | `docs/screenshots/02-filter-after-remove.png` |
| 时间线记录标签变更（含操作人、变更前后值） | `backend/app/service.py::write_tag_event`；`GET /api/crm/companies/{id}/timeline` | `docs/screenshots/03-timeline.png` |
| 停用标签：打标入口不可见，历史可查 | `POST /api/crm/tags/{id}/deactivate`；`GET /api/crm/tag-groups` 默认只返回启用标签 | `docs/screenshots/05-after-deactivate.png`、`docs/screenshots/06-bulk-select-after-deactivate.png` |

业务表统一字段：`id`（UUID 字符串）、`org_id`、`site_id`、`created_at`、`created_by`、`updated_at`、`deleted_at`；
删除一律软删除（`deleted_at`）。金额类字段在本闭环未涉及，约定以「分」为单位的整数保存。

## 2. 目录

```
backend/app/          FastAPI 应用：config / db / models / schemas / service / api / seed / main / cli
backend/migrations/   Alembic 风格迁移（0001_initial、0002_timeline_index）
frontend/             Vite + React 18 + TypeScript + TDesign 工作台页面
tests/                pytest + pytest-playwright 用例（接口契约 + 端到端旅程）
tools/                migrate.py（迁移执行器）、run_server.py（本地启动）、smoke.py
docs/screenshots/     端到端用例产出的 6 张截图
docs/checks/          ac-evidence.log / ac-evidence.json（机器可读的逐条验收证据）
```

## 3. 运行

依赖：Python 3.11+、Node 18+（本仓库在 Python 3.11.9 / Node 26 上实测）。

### 3.1 后端

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt          # Windows: .venv\Scripts\pip install -r requirements.txt
python tools/migrate.py                            # 建表（0001_initial + 0002_timeline_index）
python -m app.cli seed                             # 标签字典 v1 + 20 家企业（幂等，可重复执行）
python tools/run_server.py                         # 默认监听 [::1]:8000，见 APP_HOST / APP_PORT
```

后端命令的工作目录是 `backend/`（或把 `backend/` 加入 `PYTHONPATH`），前端构建产物由后端在 `APP_STATIC_DIR` 下托管。

### 3.2 前端

```bash
cd frontend
npm install
npm run typecheck      # tsc --noEmit，strict 模式
npm run build          # 产物 frontend/dist（仓库已附带一份，便于不装 Node 也能直接跑用例）
npm run dev            # 本地开发，/api 反向代理到 API_ORIGIN（默认 http://[::1]:8000）
```

### 3.3 数据库

默认使用 SQLite（`DATABASE_URL` 未设置时落到 `runtime/crm.db`），无需任何外部服务即可跑完所有用例。
生产/联调按 PostgreSQL 16 设计：迁移脚本与模型只使用跨方言类型，切换只需设置 `DATABASE_URL`（例如
`postgresql+psycopg://<user>:<password>@<host>:5432/<database>`）。**连接串与口令只从环境变量读取，
不写在仓库任何文件里**；用例同样支持 `TEST_DB_URL` 指向独立的测试库。

### 3.4 配置（全部来自环境变量）

| 变量 | 作用 | 默认 |
| --- | --- | --- |
| `DATABASE_URL` | SQLAlchemy 连接串 | SQLite `runtime/crm.db` |
| `APP_ORG_ID` / `APP_SITE_ID` | 写入业务表的组织与站点 | `org-demo` / `site-hq` |
| `APP_DEFAULT_ACTOR` | 未显式传操作人时的默认操作者 | `会员经理` |
| `APP_STATIC_DIR` | 前端构建产物目录 | `frontend/dist` |
| `APP_HOST` / `APP_PORT` | `tools/run_server.py` 的监听地址 | `::1` / `8000` |
| `APP_SEED_ON_STARTUP` | 启动时若无数据则自动播种 | `1`（设为 `0` 关闭） |

## 4. 测试

```bash
cd frontend && npm run build        # 用例会校验前端产物存在
cd .. && python -m pytest -q        # 全部 9 条用例
python -m pytest tests/test_api_contract.py -q   # 只跑接口契约
python -m pytest tests/test_e2e_ui.py -q         # 只跑端到端旅程（含截图）
```

首次运行浏览器用例前需要安装 Chromium：`python -m playwright install chromium`。

* `tests/conftest.py` 在空闲端口上以子进程启动**真实** uvicorn（临时 SQLite + 真实前端产物），
  用例并不 mock 应用本身；`baseline` fixture 会把库恢复到文档化基线（标签字典 v1 + 20 家企业 + 初始打标）。
* `tests/test_api_contract.py`：5 条接口契约用例，覆盖播种基线、组合筛选 AND 语义、移除标签后总量下降、
  时间线操作人与前后值、停用标签不再可选但历史仍可读。
* `tests/e2e_flow.py` + `tests/test_e2e_ui.py`：一条用户旅程（勾选 3 家 → 批量打标 → 组合筛选 → 移除 1 家 →
  看时间线 → 停用标签 → 复选打标入口），旅程期间按 1440×900、2 倍像素密度截 6 张图。
* 用例把结果写成 `docs/checks/ac-evidence.log`（`AC编号｜状态项｜期望值｜实测值｜证据文件`，竖线为全角 `｜`）
  与 `docs/checks/ac-evidence.json`，两条路径可用 `SHOT_DIR` / `CHECK_DIR` 环境变量改写。

实测：`9 passed in 21.49s`（Python 3.11.9 / Chromium 1248 / SQLite）；`tools/migrate.py` 二次执行为 `migrations applied: 0`，`python -m app.cli seed` 二次执行为 `{"tags": 0, "companies": 0, "assignments": 0}`，即两者都幂等。

## 5. 与外部系统的对接点（mock 说明）

本闭环依赖两个尚未开放的系统，仓库内以**同一接口形状的本地实现**替代，接入真实系统时只替换这两个 seam，
业务逻辑与用例不需要改动：

| Seam | 现在 | 接入真实系统时 |
| --- | --- | --- |
| **S2-CRM** 会员企业主数据（企业编号、名称、城市、行业、人数、会员等级） | `backend/app/seed.py::COMPANIES` 提供 20 家虚构企业，写入 `crm_company` 表 | 改为从 S2-CRM 同步/查询，`GET /api/crm/companies` 仍然返回 `CompanyOut` 结构，`code` 即 S2-CRM 企业编号；同步任务建议保留 `org_id`/`site_id` 过滤 |
| **S2-TAX** 标签字典中心（三组标签的权威定义与启停状态） | `backend/app/seed.py::TAG_GROUPS` 落库为 `crm_tag_definition`，停用以 `active=false` 表示 | 改为订阅 S2-TAX 字典；本地 `active` 作为缓存位，停用事件到达后由 `POST /api/crm/tags/{id}/deactivate` 同一段服务逻辑处理 |
| 身份与操作人 | `APP_DEFAULT_ACTOR`（默认 `会员经理`），接口允许请求体覆盖 | 由网关下发的登录态取值，写入 `created_by` 与时间线的 `actor` |

除此之外没有其它外部依赖：不访问网络、不依赖时钟精度、不调用第三方服务。

## 6. 数据与安全

* 企业名称、城市、人数、标签全部为虚构测试数据，仅用于演示筛选与打标，不含任何真实客户信息。
* 仓库内不含任何密钥、令牌、口令、内网地址或个人联系方式；数据库连接串只从环境变量读取。
* 页面与接口均使用软删除，时间线只追加不修改，满足「可追溯」要求。

## 7. 证据

| 文件 | 内容 |
| --- | --- |
| `docs/screenshots/01-filter.png` | 批量打标成功后，按「人工智能 + 融资」筛选，结果 6 家 |
| `docs/screenshots/02-filter-after-remove.png` | 从 C012 移除「人工智能」后，结果 5 家且该企业不再出现 |
| `docs/screenshots/03-timeline.png` | 时间线：标签变更、操作人 会员经理、变更前 人工智能、高端装备 → 变更后 高端装备 |
| `docs/screenshots/04-before-deactivate.png` | 停用前：「场地」标签在字典中为启用，3 家企业持有 |
| `docs/screenshots/05-after-deactivate.png` | 停用后：「场地」状态为已停用，使用计数仍为 3 |
| `docs/screenshots/06-bulk-select-after-deactivate.png` | 停用后：批量打标下拉里已经没有「场地」 |
| `docs/checks/ac-evidence.log` | 16 行逐条断言（AC编号｜状态项｜期望值｜实测值｜证据文件），全部 pass=True |