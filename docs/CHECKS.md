# 验收自检说明

本目录是端到端用例运行后落下的机器可读证据，平台评审可直接读文本比对：

* `ac-evidence.log` —— 每次运行 `python -m pytest tests/test_e2e_ui.py` 由旅程重新生成，
  一行一条断言，5 个字段固定为 `AC编号｜状态项｜期望值｜实测值｜证据文件`（分隔符是全角竖线 `｜`）。
  每行的「期望值」与「实测值」必须逐字相等才算通过；当前 16 条全部相等。
* `ac-evidence.json` —— 同一批断言的 JSON 形式（含 `ac` / `item` / `expect` / `actual` / `evidence` / `pass` / `recorded_at`），
  16 条断言的 `pass` 全部为 `true`；只要有一条不一致，`journey` fixture 会在收尾时失败，整套用例随之变红。
* `test-run.log` —— `python -m pytest -v` 的完整输出（12 条用例逐条 PASSED，SQLite 路径）。
* `server-boot.log` —— 服务冷启动后 7 条探针的真实输出。
* `test-run-postgres.log` —— 同一套用例在 PostgreSQL 上运行的完整输出（12 条 PASSED），证明不是只跑 SQLite。

## 断言如何产生

断言值全部取自**运行中的真实组件**，没有任何硬编码的期望值伪装成实测值：

| AC | 采集方式 |
| --- | --- |
| AC1 页面结果数与接口总数一致 | 浏览器里读 `[data-testid=result-total]` 的文本，与 `GET /api/crm/companies?tags=` 的 `total` 字段、以及表格行数三方比对 |
| AC2 移除标签后企业消失 | 点击标签上的关闭按钮后重新读取页面结果数与接口 `total`，并确认该企业编号已不在结果集中 |
| AC3 时间线含操作人与前后值 | 打开该企业时间线抽屉，读取 `标签变更` 事件的操作人以及变更前/变更后文本 |
| AC4 停用标签不可选、历史仍可查 | 停用后重新展开批量打标下拉，枚举全部可见选项；同时用接口确认仍持有该标签的企业数量不变 |

## 截图

截图由同一次旅程产出，viewport 1440×900、device_scale_factor=2，见 `docs/screenshots/`：

| 文件 | 对应断言 |
| --- | --- |
| `01-filter.png` | AC1（结果 6 家）、批量打标成功提示 |
| `02-filter-after-remove.png` | AC2（结果 5 家） |
| `03-timeline.png` | AC3（标签变更 / 操作人 / 变更前后值） |
| `04-before-deactivate.png` | AC4 停用前状态 |
| `05-after-deactivate.png` | AC4 停用后字典状态 |
| `06-bulk-select-after-deactivate.png` | AC4 停用后打标下拉不再提供该标签 |