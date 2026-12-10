# 评测与测试记录

## 复跑

将 `ADPILOT_TEST_DATABASE_URL` 指向可创建 schema 的测试 PostgreSQL。评测和后端集成测试使用独立的临时 schema，运行结束后清理各自的数据。

~~~bash
uv run pytest -q
uv run python -m adpilot.evaluate --out docs/eval-results.json
npm run build
npm run test:e2e
~~~

浏览器测试默认访问本地 8010 端口，可通过 `ADPILOT_E2E_URL` 指向已初始化的 Preview。Linux CI 使用 Playwright Chromium。也可通过 `PLAYWRIGHT_CHROME` 使用已安装的 Chrome。

配置 Qwen 端点和服务端密钥后，用 `uv run python -m adpilot.evaluate --live --seed 4079` 复测实时工具调用。`--live` 要求每条诊断取得通过引用校验的模型结果。

## 覆盖

| 项目 | 判定 |
|---|---|
| 指标准确性 | 已知基础量的 CPA、CVR、ROAS 等可复算，SQL 聚合与下钻金额一致。 |
| 异常识别 | 使用独立种子 4079、6251、12331。对五类场景及正常对照核查告警键、日期和指标。 |
| 归因完整性 | 多因素案例必须同时提出转化链路和流量成本待核实项。 |
| 工具与 SOP | 检查必需工具、所选 SOP 和每条事实的稳定引用。模拟兼容接口的模型请求，验证合法调用及错误作用域的回退。 |
| 幻觉控制 | 统计未解析的证据引用。模型只负责候选 ID，指标仍以 SQL 和 Python 结果为准。 |
| 数据与浏览器流程 | 预检、字段映射、重复输入、延迟回补、两会话隔离、执行复查、脚本标签和竞品筛选。 |

## 2026-12-10 本地验收

后端 12 项通过，Playwright 4 条流程通过。独立合成案例的告警、归因、SOP 和工具轨迹见 [评测原始记录](eval-results.json)。效果窗口与评测分数来自合成样例。

三个留出种子的固定范围检测 precision 和 recall 均为 1.00。五类共 15 个诊断检查通过，正常对照计划未触发告警，未解析的证据引用为 0。

使用本地 llama.cpp 的 Qwen3-1.7B（Q4_K_M）跑了五类真实推理。迭代前有三类通过，转化异常和预算调整触发规则回退。精简候选 ID 的上下文后，五类均通过工具与引用校验。线上百炼使用独立服务端密钥。[实际模型调用记录](qwen-local-results.json)

Vercel 临时预览接入 Neon 后，五个页面直达与健康检查均返回 200，Playwright 的四条流程全部通过。带鉴权的日报入口手动运行成功，发布了统计至 2026-12-09 的样例并更新五份日报。常驻项目的自动调度在认领并发布生产配置后验收。[GitHub Actions 验收记录](https://github.com/20435217nn-del/adpilot/actions/runs/48582317406)
