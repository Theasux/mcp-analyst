# MCP Analyst

MCP Analyst 是一个**可审计的数据分析 Agent**：用户用自然语言提问，Agent 通过独立的 MCP Server 查询电商业务数据库，执行只读 SQL、生成图表，并展示完整工具调用轨迹。

它不是普通 ChatBI 套壳，而是把「Agent 规划、MCP 工具、SQL 安全、审计追踪、可视化」组合成一个完整工程闭环。

## 项目亮点

- 独立 FastMCP Server，暴露工具和 Schema Resource
- 支持内存 MCP 传输和 Streamable HTTP 跨进程传输
- LangChain + DeepSeek Function Calling Agent Loop
- DeepSeek 无 Key 时自动使用真实 MCP 查询演示模式
- 只读 SQL 双重防护：SQL 白名单 + SQLite `query_only` + authorizer
- 工具调用轨迹：名称、参数、结果、状态、耗时
- SQLite 持久化会话、消息、运行记录和工具事件
- SSE 实时推送 Agent 事件
- Web 工作台展示回答、查询结果表格和动态图表
- 10 条 MCP 工具级评测集
- Docker Compose 双服务部署

## 业务场景

面向电商经营分析，例如：

- 各地区销售额和销量排名
- 各渠道销售额与贡献
- 品类销售表现
- 退款原因与退款金额
- 库存概览
- 月度销售趋势
- 商品销售排行
- 渠道投放转化情况

目标用户：运营、市场、产品经理、业务分析与数据团队。

## 架构

```text
Web UI
  │
  ├── POST /api/chat/stream  (SSE)
  │
FastAPI
  │
Agent Runtime
  ├── DeepSeek Function Calling
  ├── Tool selection loop
  ├── Demo fallback
  └── Run / Tool Event tracing
  │
MCP Client
  ├── memory transport (local)
  └── Streamable HTTP (deployment)
  │
Sales Data MCP Server
  ├── list_tables
  ├── get_table_schema
  ├── run_readonly_sql
  ├── profile_column
  └── build_chart_spec
  │
SQLite Sales Database
```

MCP Resource：

```text
schema://database
```

## 目录结构

```text
mcp-analyst/
├── app/
│   ├── main.py                  # FastAPI 入口
│   ├── config.py                # 环境配置
│   ├── container.py             # 服务组装
│   ├── mcp_client.py            # 持久 MCP 客户端
│   ├── agent/
│   │   ├── runtime.py           # Function Calling Agent Loop
│   │   └── prompts.py
│   ├── db/
│   │   └── audit.py             # 会话、运行与 Trace 持久化
│   ├── api/
│   │   ├── chat.py              # SSE 聊天
│   │   ├── sessions.py
│   │   └── meta.py              # 健康检查、工具、运行详情
│   └── static/                  # Web 工作台
├── mcp_servers/
│   ├── sales_server.py          # FastMCP 数据服务
│   └── sql_guard.py             # 只读 SQL 安全层
├── scripts/
│   └── build_sales_db.py        # 可复现样例库
├── tests/
├── eval/
├── docs/PROJECT_REPORT.md
├── requirements.txt
├── Dockerfile
└── docker-compose.yml
```

## 快速开始

```powershell
cd D:\accu\别的\工作\agent详细教学\agent训练\agent项目\项目-langchain\mult_agent\mult_agent\example\langchain_example\mcp-analyst
.\.venv\Scripts\Activate.ps1
python scripts\build_sales_db.py
uvicorn app.main:app --reload
```

打开：

- Web 工作台：<http://127.0.0.1:8000>
- API 文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/api/health>

默认 `MCP_MODE=memory`，无需启动第二个服务。

未配置 `DEEPSEEK_API_KEY` 时，演示模式仍会调用真实 MCP 工具并展示真实 SQL 查询结果，只是不会进行 DeepSeek 自然语言推理。

## 接入 DeepSeek

编辑 `.env`：

```env
DEEPSEEK_API_KEY=sk-你的密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
MCP_MODE=memory
```

重启服务：

```powershell
uvicorn app.main:app --reload
```

建议先问：

```text
各销售渠道的销售额和销量是多少？哪个渠道贡献最高？
```

## 独立运行 MCP HTTP Server

终端 1：

```powershell
python -m mcp_servers.sales_server --transport http --host 127.0.0.1 --port 8766
```

终端 2，修改 `.env`：

```env
MCP_MODE=http
MCP_SERVER_URL=http://127.0.0.1:8766/mcp
```

然后启动 FastAPI：

```powershell
uvicorn app.main:app --reload
```

## MCP 工具

| 工具 | 作用 |
|---|---|
| `list_tables` | 列出表和字段结构 |
| `get_table_schema` | 获取指定表 Schema |
| `run_readonly_sql` | 执行只读 SELECT/WITH SQL |
| `profile_column` | 统计字段分布 |
| `build_chart_spec` | 生成前端图表配置 |

## SQL 安全策略

1. SQL 文本必须为单条 `SELECT` 或 `WITH`
2. 拒绝 `INSERT/UPDATE/DELETE/DROP/ALTER/ATTACH/PRAGMA` 等关键字
3. SQLite 连接使用 `mode=ro`
4. 启用 `PRAGMA query_only = ON`
5. SQLite authorizer 拒绝写操作
6. 查询结果限制最大行数
7. progress handler 限制执行时间
8. 所有工具调用写入审计库

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 服务、LLM 和 MCP 状态 |
| GET | `/api/tools` | MCP 工具清单与 Schema |
| GET | `/api/sample-questions` | 示例问题 |
| POST | `/api/chat/stream` | SSE Agent 运行 |
| GET | `/api/sessions` | 会话列表 |
| GET | `/api/sessions/{id}` | 会话详情 |
| GET | `/api/runs/{id}` | 运行记录和完整工具轨迹 |

SSE 事件：

```text
session
run
tool_start
tool_result
delta
done
error
```

## 测试

```powershell
python -m pytest
```

覆盖：

- SQL 写操作和多语句拦截
- 查询行数限制
- SQLite 只读执行
- MCP 工具发现与调用
- 字段统计分析
- API 健康检查
- SSE Agent 运行
- 会话持久化
- 工具轨迹持久化

## 评测

```powershell
python eval\run_eval.py
```

输出：`eval/latest_report.json`

当前结果：

```text
cases: 10
execution_success_rate: 1.0
expected_result_rate: 1.0
avg_latency_ms: ~21 ms
```

说明：这是 10 条合成数据的工具级回归评测，不是生产准确率。

## Docker

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Compose 会启动：

- `mcp-server`：独立 MCP HTTP 服务
- `app`：FastAPI + Web 工作台

## 已知限制

- 样例数据库是合成数据
- DeepSeek 真实 Function Calling 尚未在没有 API Key 的环境中做在线验证
- 当前只读分析，不支持写操作和人工审批队列
- 会话级权限和用户认证尚未实现
- 图表为内置轻量渲染，不是完整 BI 引擎

## 设计文档

- [项目总结与面试八股](docs/PROJECT_REPORT.md)
- [阶段记录](docs/STAGES.md)

