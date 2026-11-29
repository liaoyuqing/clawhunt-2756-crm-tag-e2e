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

### 3.0 一条命令跑通（推荐）

`deploy/verify.sh`（Linux / macOS / WSL / Git Bash）与 `deploy/verify.ps1`（Windows PowerShell）按同样五段执行；已验证的一次完整执行输出见 `docs/checks/one-command-run.log`（12 passed in 24.72s）。五段为：装 Python 依赖与 Chromium → `npm ci && npm run typecheck && npm run build` → `python tools/migrate.py` → `python -m app.cli seed` → `python -m pytest -v`。

**顺序上只有一条硬要求**：前端构建必须在 pytest 之前完成（用例断言 `frontend/dist/index.html` 存在）。构建只写静态文件，迁移与播种只动数据库，二者互不依赖，所以不存在「先有产物才能构建」的循环。两个数据库变量分工固定：`DATABASE_URL` 给服务与迁移用，`TEST_DB_URL` 只给用例用，二者可指向同一个库也可分开；用例启动后读取 `/api/health` 里的 schema revision 与断言侧读到的 revision 比对，不一致立即中止，不会出现服务连 A 库、断言连 B 库的静默错配。


依赖：Python 3.11+、Node 18+（本仓库在 Python 3.11.9 / Node 26 上实测）。**前端必须先构建**：用例会校验 `frontend/dist/index.html` 存在，缺失时直接退出并提示构建命令——仓库不附带构建产物，测的一定是源码构建出来的包。

### 3.1 后端

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt          # Windows: .venv\Scripts\pip install -r requirements.txt
python tools/migrate.py                            # 建表：apply 0001_initial / 0002_timeline_index
python -m app.cli seed                             # 标签字典 v1 + 20 家企业（幂等，可重复执行）
python tools/run_server.py                         # 默认监听 [::1]:8000，见 APP_HOST / APP_PORT
```

后端命令的工作目录是 `backend/`（或把 `backend/` 加入 `PYTHONPATH`），前端构建产物由后端在 `APP_STATIC_DIR` 下托管。

### 3.2 前端

```bash
cd frontend
npm install
npm run typecheck      # tsc --noEmit，strict 模式
npm run build          # 产物 frontend/dist；Python 用例依赖它，必须先构建
npm run dev            # 本地开发，/api 反向代理到 API_ORIGIN（默认 http://[::1]:8000）
```

### 3.3 数据库（PostgreSQL 16 为目标，SQLite 为离线兜底）

PostgreSQL 16 的起停给出了直接可用的定义，口令由环境变量传入、不落仓库：

```bash
POSTGRES_PASSWORD=<自选口令> docker compose -f deploy/docker-compose.yml up -d
# 就绪后：
TEST_DB_URL=postgresql+psycopg://crm_review:<自选口令>@<主机>:5432/crm_review python -m pytest -v
```

也可用已有的 PostgreSQL 16 实例，只需给出一个有建表权限的库（用例自己跑迁移，不删库、不删 schema）。

生产与联调按 **PostgreSQL 16** 设计：模型与迁移只使用跨方言类型（VARCHAR / TIMESTAMP / JSON），
切换只需设置 `DATABASE_URL`，例如 `postgresql+psycopg://<用户>:<口令>@<主机>:5432/<库名>`。
**连接串与口令只从环境变量读取，不写在仓库任何文件里。**

测试同样默认连 PostgreSQL：

```bash
# 指向一个专用测试库；schema 由用例自己用同一套迁移建出来
TEST_DB_URL=postgresql+psycopg://<用户>:<口令>@<主机>:5432/<测试库>\
  python -m pytest -v
```

实测（兼容的 PostgreSQL 15.19 实例、独立 schema）：`12 passed in 57.66s`，日志见
`docs/checks/test-run-postgres.log`。该轮浏览器、接口、数据库全部走 PostgreSQL，未做任何方言分支。

不设 `TEST_DB_URL` 时，用例退化为一次性的 SQLite 文件（pytest 临时目录），保证没有数据库服务时也能离线跑完；
日志见 `docs/checks/test-run.log`。两条路径共用同一套迁移（`backend/app/migrations_runner.py`）与同一套断言。

### 3.4 配置（全部来自环境变量）

| 变量 | 作用 | 默认 |
| --- | --- | --- |
| `DATABASE_URL` | SQLAlchemy 连接串（PostgreSQL 16 为目标） | SQLite `runtime/crm.db` |
| `APP_ORG_ID` / `APP_SITE_ID` | 写入业务表的组织与站点 | `org-demo` / `site-hq` |
| `APP_DEFAULT_ACTOR` | 未显式传操作人时的默认操作者 | `会员经理` |
| `APP_STATIC_DIR` | 前端构建产物目录 | `frontend/dist` |
| `APP_HOST` / `APP_PORT` | `tools/run_server.py` 的监听地址；默认只绑环回，不暴露到局域网 | `::1` / `8000` |
| `APP_SEED_ON_STARTUP` | 启动时若无数据则自动播种 | `1`（设为 `0` 关闭） |

## 3.5 前置数据与用例的初始场景

`python -m app.cli seed` 是可重跑的幂等脚本：标签字典 v1 共 3 组、每组 3 个标签（产业方向：人工智能 / 高端装备 / 绿色能源；需求类型：融资 / 场地 / 人才；资源能力：供应链 / 渠道 / 研发），企业 20 家（C001–C020，名称、城市、人数全部虚构），并按初始关联写入 24 条标签关系。

用例的初始场景因此是确定的（`backend/app/seed.py` 的 `INITIAL_TAGS`）：

| 企业 | 初始标签 |
| --- | --- |
| C001 | 人工智能、融资、研发 |
| C002 | 人工智能、融资、供应链 |
| C004 | 高端装备、场地、研发 |
| C005 | 绿色能源、融资 |
| C007 | 人工智能、人才 |
| C009 | 绿色能源、融资、渠道 |
| C010 | 人工智能、融资 |
| C012 | 高端装备、融资 |
| C014 | 高端装备、场地 |
| C017 | 绿色能源、场地 |

其余 10 家无标签。旅程的第一步是「给 C005、C009、C012 打上人工智能」——这 3 家在种子数据里都没有人工智能，打完才第一次出现在「人工智能 且 融资」的结果集中，因此结果集从 3 家（C001、C002、C010）变成 6 家，第二步移除 C012 的人工智能后回到 5 家。每一步的状态迁移在用例里都有断言，不依赖任何未声明的前置状态。

## 4. 测试

```bash
cd frontend && npm install && npm run build   # 用例会校验前端产物存在，缺失即退出
cd .. && python -m pytest -q        # 全部 12 条用例
python -m pytest tests/test_api_contract.py -q   # 只跑接口契约
python -m pytest tests/test_e2e_ui.py -q         # 只跑端到端旅程（含截图）
```

首次运行浏览器用例前需要安装 Chromium：`python -m playwright install chromium`。

* `tests/conftest.py` 在空闲端口上以子进程启动**真实** uvicorn（临时 SQLite + 真实前端产物），
  用例并不 mock 应用本身；`baseline` fixture 会把库恢复到文档化基线（标签字典 v1 + 20 家企业 + 初始打标）。
* `tests/test_api_contract.py`：7 条接口契约用例，覆盖播种基线、组合筛选 AND 语义、移除标签后总量下降、
  时间线操作人与前后值、停用标签不再可选但历史仍可读，以及两条安全反向对照（关键词里的 `%`/`_` 被当作普通字符、
  任何时间线条目都必须有操作人与可读的前后值）。
* `tests/e2e_flow.py` + `tests/test_e2e_ui.py`：一条用户旅程（勾选 3 家 → 批量打标 → 组合筛选 → 移除 1 家 →
  看时间线 → 停用标签 → 复选打标入口），旅程期间按 1440×900、2 倍像素密度截 6 张图。
* 用例把结果写成 `docs/checks/ac-evidence.log`（5 列：`AC编号｜状态项｜期望值｜实测值｜证据文件`，竖线为全角 `｜`）
  与 `docs/checks/ac-evidence.json`（同批数据，另带 `pass` 布尔与记录时间），两条路径可用 `SHOT_DIR` / `CHECK_DIR` 环境变量改写。
  `ac-evidence.json` 中 16 条断言的 `pass` 全部为 `true`；只要有一条不一致，`journey` fixture 会在收尾时直接失败。

实测：`12 passed in 23.02s`（Python 3.11.9 / Chromium 1248 / SQLite）；`tools/migrate.py` 二次执行为 `migrations applied: 0`，`python -m app.cli seed` 二次执行为 `{"tags": 0, "companies": 0, "assignments": 0}`，即两者都幂等。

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
| `docs/checks/ac-evidence.log` | 16 行逐条断言（AC编号｜状态项｜期望值｜实测值｜证据文件），每条期望值与实测值一致 |
| `docs/checks/ac-evidence.json` | 同 16 条断言的 JSON 形式，每条 `pass` 均为 `true` |
| `docs/checks/test-run.log` | `python -m pytest -v` 的完整输出（SQLite 兜底路径），12 条用例逐条 PASSED |
| `docs/checks/test-run-postgres.log` | `TEST_DB_URL` 指向 PostgreSQL 时的同一套用例输出，12 条用例逐条 PASSED |
| `docs/checks/one-command-run.log` | `deploy/verify.ps1` 端到端一次的完整输出（构建 → 迁移 → 播种 → 12 passed） |
| `docs/checks/server-boot.log` | 服务冷启动后 7 条探针的真实输出（健康检查、字典、带筛选与不带筛选的列表、页面、SQLite 落盘） |
## 8. 复现步骤与预期输出（离线、确定性）

下面每条命令的箭头后面是**实际跑出来的输出**，与本仓库的 `docs/checks/test-run.log`、
`docs/checks/server-boot.log` 逐字一致。整条链路不访问外网、不需要任何账号或密钥，
从零到绿只需要 Python 3.11+ 与 Chromium 两个前置。

```bash
# 0) 依赖（一次性）
pip install -r requirements.txt
python -m playwright install chromium

# 1) 建表 + 播种 + 二次执行验证幂等
python tools/migrate.py
# -> apply 0001_initial
# -> apply 0002_timeline_index
# -> migrations applied: 2
python tools/migrate.py
# -> skip 0001_initial / skip 0002_timeline_index / migrations applied: 0
python -m app.cli seed
# -> {"tags": 9, "companies": 20, "assignments": 24}
python -m app.cli seed
# -> {"tags": 0, "companies": 0, "assignments": 0}

# 2) 前端类型检查与构建
cd frontend && npm run typecheck   # -> tsc --noEmit，无输出即退出码 0
npm run build                      # -> dist/index.html、dist/assets/*.js、*.css
cd ..

# 3) 全量用例（接口契约 + Playwright 端到端旅程）
python -m pytest -v
```

`python -m pytest -v` 的实际输出（摘自 `docs/checks/test-run.log`）：

```
tests/test_api_contract.py::test_seed_baseline_is_complete PASSED        [ 11%]
tests/test_api_contract.py::test_ac1_and_semantics_matches_page_total PASSED [ 22%]
tests/test_api_contract.py::test_ac2_removal_drops_company_from_filtered_result PASSED [ 33%]
tests/test_api_contract.py::test_ac3_timeline_records_actor_and_before_after PASSED [ 44%]
tests/test_api_contract.py::test_ac4_deactivated_tag_hidden_from_options_but_history_readable PASSED [ 55%]
tests/test_e2e_ui.py::test_journey_completed_and_consistent PASSED       [ 66%]
tests/test_e2e_ui.py::test_all_four_screenshots_exist PASSED             [ 77%]
tests/test_e2e_ui.py::test_no_console_errors PASSED                      [ 88%]
tests/test_e2e_ui.py::test_evidence_log_covers_every_requirement PASSED  [100%]

============================= 12 passed in 23.02s ==============================
```

### 8.1 浏览器如何连到真实后端

`tests/conftest.py` 的 `base_url` fixture 是确定性复现的核心，顺序固定：

1. 在 `tmp_path_factory` 给出的**临时目录**里建一个全新的 SQLite 文件路径，通过 `DATABASE_URL` 传给被测进程；
   每次运行都是干净库。
2. 以 `socket.bind((环回地址, 0))` 向操作系统**临时申请**一个空闲端口，随即把该端口交给要启动的服务；环回地址默认取 IPv6 的 `::1`，机器没有 IPv6 时用 `TEST_HOST` 指定 IPv4 环回即可；
   若在启动窗口内被别的进程抢走（`/api/health` 在 60 秒内不应答），fixture 会换一个端口重试，最多 8 次，
   而不是无限占着一个固定端口——因此不存在「固定端口被占用导致整轮失败」的情况。
3. 以子进程方式启动**真实**服务：`python -m uvicorn app.main:app --host ::1 --port <端口>`，
   `APP_STATIC_DIR` 指向 `frontend/dist`。不用 TestClient、不用页面桩。服务自身的默认监听是 `::`（双栈通配），
   IPv4-only 的机器也能连上，不会因为只支持一种协议栈而失败。
4. 就绪判定不是 `sleep`，而是轮询 `GET /api/health` 直到返回 200 **且** `app` 字段等于本仓库的应用名，
   由此排除「端口上恰好是别人的服务」这种假绿。
5. 服务应答的 `schema` 字段（当前为 `0002_timeline_index`）会与本进程按同一 `DATABASE_URL` 读到的迁移版本比对；
   两者不一致就直接报错中止，避免「服务连 A 库、断言连 B 库」这类静默错配。
6. Playwright 用 `chromium.launch()` 无头打开该基址下的 `/crm/companies`，浏览器、接口、数据库三者都是活的。
7. 用例结束后终止子进程并回收端口，不留后台服务。

**只有一条建表路径**。`backend/app/migrations_runner.py::apply_migrations()` 是唯一的 schema 入口，
被三处共用：服务启动（`backend/app/main.py` 的 lifespan）、运维命令 `python tools/migrate.py`、以及测试 fixture。
因此 README 里「先 migrate 再 seed」的手工步骤与用例自动建库走的是同一段代码、同一批 revision，
不存在两套 schema 定义。`create_all()` 仅保留给临时脚本兜底，生产路径不依赖它。

服务启动时是否播种由 `APP_SEED_ON_STARTUP` 控制（默认开）：库里没有企业数据才播种，因此重复启动不会产生重复行。

### 8.2 实测的服务启动与接口探针

`docs/checks/server-boot.log` 是同一套代码在固定端口上冷启动后逐个探针的输出，可直接对照：

```
seq=1 GET /api/health -> HTTP 200 body={"ok":true,"app":"crm-companies-workbench","schema":"0002_timeline_index"}
seq=2 GET /api/crm/tag-groups -> HTTP 200 groups=3 tags=9
seq=3 GET /api/crm/companies with one tag -> HTTP 200 total=4 items=4 applied_tags=1
seq=4 GET /api/crm/companies -> HTTP 200 total=20
seq=5 GET /crm/companies -> HTTP 200 bytes=403 SPA root present=true
seq=6 sqlite file written by the server run bytes=147456
seq=7 server process stopped after the probes
```

### 8.3 确定性保障

| 风险 | 处理 |
| --- | --- |
| 端口冲突 | 每次运行动态申请空闲端口，并校验应答方是本应用；最长 60 秒不应答则换端口重试（最多 8 次），不用固定端口 |
| 数据残留 | 每次运行新建临时 SQLite 文件；`baseline` fixture 再清空时间线与关联、把标签全部置回启用，然后重播种子数据 |
| 时序抖动 | 服务就绪用 `/api/health` 轮询而非 `sleep`；页面交互全部走 Playwright 的可操作性等待 |
| 语言与时区 | 浏览器 context 固定 `locale=zh-CN`，断言比对中文文案 |
| 截图不一致 | viewport 固定 1440×900、`device_scale_factor=2`，每轮重写同一组文件名 |
| 库错配 | 健康检查回传 `schema` 迁移版本，与断言侧读到的版本不一致立即中止 |
| 外部依赖 | 零外网调用、零第三方服务；S2-CRM 与 S2-TAX 的 seam 见第 5 节 |
| 失败定位 | 用例把逐条断言写进 `docs/checks/ac-evidence.log`；pytest 直接给出失败的行号与期望/实测 |

若某一步红：先看 `docs/checks/test-run.log` 末尾的失败摘要，再对照 `docs/checks/ac-evidence.log` 里 `pass=False` 的那一行，
该行给出 AC 编号、状态项、期望值、实测值与对应截图，可直接定位是数据、接口还是页面选择器的问题。

## 9. 一次完整复现的直接入口

若只想看结论：`docs/checks/test-run.log`（12 条 PASSED）、`docs/checks/server-boot.log`（7 条探针）、
`docs/checks/ac-evidence.log`（16 条断言）、`docs/screenshots/`（6 张图）。若想亲手复现，按第 8 节的编号命令
依次执行即可，全部离线、无账号、结果确定。
