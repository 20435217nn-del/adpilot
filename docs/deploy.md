# Vercel 与 Neon 部署

## 数据库

在 Vercel Marketplace 添加 Neon，或连接现有 Neon PostgreSQL。运行时设置 `DATABASE_URL` 为 pooled URL。迁移时可配置 `DATABASE_URL_UNPOOLED` 为直连 URL。应用和数据库区域尽量邻近。[Vercel Postgres](https://vercel.com/docs/postgres) · [Neon 连接池](https://neon.com/docs/connect/connection-pooling)

~~~bash
uv sync --locked
uv run python -m adpilot.cli seed
~~~

初始化后，通过 `/api/health` 检查数据库和样例。Preview 使用独立 Neon 分支时，对该分支运行相同的迁移和初始化。

## Vercel

用 GitHub 仓库创建 Vercel 项目，选择仓库根目录与 FastAPI preset。`vercel.json` 提供 `npm ci`、`npm run build` 和 Cron 配置。同一项目提供 React 页面及 Python API。[Vercel FastAPI](https://vercel.com/docs/frameworks/backend/fastapi)

| 环境变量 | 用途 |
|---|---|
| `DATABASE_URL` | Neon 运行时连接，建议设为敏感变量。 |
| `CRON_SECRET` | 高熵随机值，用于校验 Vercel 发出的定时请求。 |
| `DASHSCOPE_API_KEY` | 部署拥有者在环境设置中填入，用来启用实时 Qwen。 |
| `DASHSCOPE_BASE_URL`、`ADPILOT_MODEL` | 默认百炼兼容端点和 `qwen-plus`，可按账号地域调整。 |
| `ADPILOT_AI_DAILY_LIMIT` | 默认全站每日可预留 40 次 AI 运行。每会话最多 6 次。 |

Hobby Cron 每天一次，配置 `0 2 * * *` 对应上海时间 10 点整至 10 点 59 分之间触发。运行记录中应区分手动触发和实际定时触发。[Vercel Cron 频率](https://vercel.com/docs/schedules/cron-jobs/usage-and-pricing) · [Cron 鉴权](https://vercel.com/docs/schedules/cron-jobs/manage-cron-jobs)

## 验收

1. 用匿名浏览器打开部署链接，检查健康接口与初始看板。
2. 按 README 走完 CPA 诊断至任务复查，验证日报下载和样例短片播放。
3. 配置模型后跑一条诊断，查看工具记录中的模型调用。
4. 查看生产环境首次实际 Cron 执行，切换到日更样例查看已保存日报。
5. 用面试目标网络复测生产链接及载入时间。
