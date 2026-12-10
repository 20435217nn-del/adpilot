# AdPilot · AI 广告投放与创意决策工作台

AdPilot 是一个面向广告投手、编导和项目负责人的中文工作台。体验从千川 CPA 告警开始，沿着计划、素材、原始报表、SOP 和任务复查走完一次可追溯的投放决策。

演示采用虚构个护品牌「沐序」。千川样例展示成交，聚光样例展示种草。免登录试用会话保留 24 小时，CSV 和任务按会话隔离。

![AdPilot 投放总览](docs/dashboard.webp)

## 五分钟演示

1. 在**投放总览**点击「短视频放量｜温和洁面」，查看素材表现。返回计划后打开最新 CPA 告警。
2. 在**AI 异常诊断**核对 CPM、CTR、CVR、素材点击缺口和原始报表行。展开工具调用记录和 SOP。
3. 针对更新开头钩子的建议创建任务，在**策略任务**记录已执行，保留预填的执行日期。
4. 点击「推进回放 3 天」，核对行动前后三个到齐日的同口径 CTR，然后保存复查。
5. 在**数据接入**试用 CSV 样例，在**素材中心**提取广告脚本标签或生成竞品简报。

## 本地运行

需要 Python 3.12、Node.js 22+、uv 和可连接的 PostgreSQL。复制 `.env.example` 为 `.env` 并填写本地数据库连接。使用现有 PostgreSQL 或 Neon 均可。

~~~bash
uv sync --locked
npm ci
uv run python -m adpilot.cli seed
npm run build
uv run uvicorn app:app --host 127.0.0.1 --port 8010
~~~

打开 [本地工作台](http://127.0.0.1:8010) 或 [FastAPI 接口文档](http://127.0.0.1:8010/api/docs)。前端开发时可另起 `npm run dev`，由 Vite 将 `/api` 代理到 8000 端口的 Uvicorn。

~~~bash
uv run python -m adpilot.cli samples samples
uv run python -m adpilot.cli daily --through 2026-12-10
~~~

`seed` 自动运行迁移，再发布固定种子的 60 天样例。`samples` 生成两种可直接上传的 CSV。`daily` 使用和 Vercel 调度相同的处理服务，写入同步水位与日报。

## 部署与测试

- [Vercel 与 Neon 部署](docs/deploy.md)
- [评测方法、实测记录与复跑命令](docs/evaluation.md)
- [一页中文求职作品说明](docs/portfolio.pdf)

## 阅读代码

| 想解释的问题 | 从这里读起 |
|---|---|
| 一行平台日报怎样变成可对账的事实 | [数据字典](docs/data-dictionary.md) · [Mock 生成器](adpilot/mock.py) · [CSV 清洗与导入](adpilot/ingest.py) |
| 为什么比率不能对素材行直接取平均 | [汇总 SQL 和指标计算](adpilot/metrics.py) · [告警规则](adpilot/alerts.py) |
| Agent 如何拿到证据，模型输出怎样约束 | [AI 工作流](docs/agent-workflow.md) · [工具编排](adpilot/agent.py) |
| 为什么数据回补只改变当前访客的案例 | [产品架构与回放逻辑](docs/architecture.md) · [调度](adpilot/jobs.py) |
| 如何复查行动后的指标变化 | [任务复查](adpilot/tasks.py) · [试用流程测试](e2e/workspace.spec.ts) |

面试里可以用一个 CPA 告警讲三件事。先用 SQL 对账消耗和订单。再用 CPM、CTR、CVR 与素材贡献定位要核对的环节。最后说明任务观察窗口里实际发生了什么，以及仍需要验证的假设。
