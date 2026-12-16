# MCP Analyst

**基于 MCP 与 LangChain Tool Calling 的可审计数据分析 Agent**

MCP Analyst 是一个面向电商经营分析场景的 AI 数据分析 Agent。用户通过自然语言提出分析需求，Agent 通过 MCP 协议发现并调用数据工具，执行只读 SQL 查询，完成数据分析与图表生成，并将完整的工具调用过程持久化，支持查询结果追溯与运行记录审计。

项目围绕 Agent 编排、MCP 工具集成、SQL 安全控制、运行过程追踪和数据可视化构建完整的数据分析链路。

## 1. 核心功能

| 模块 | 功能 |
|---|---|
| MCP Server | 基于 FastMCP 构建独立数据服务，暴露 Tools 和 Schema Resource |
| Agent Runtime | 基于 LangChain 与 DeepSeek Function Calling 实现工具选择和多轮调用 |
| 数据查询 | 根据数据库 Schema 生成只读 SQL，查询电商业务数据 |
| SQL 安全 | SQL 语句校验、SQLite 只读连接、Authorizer、行数限制和超时控制 |
| Agent Trace | 记录工具名称、调用参数、执行结果、状态和耗时 |
| 数据持久化 | 使用 SQLite 保存会话、消息、运行记录和工具事件 |
| 实时交互 | 基于 FastAPI + SSE 推送 Agent 运行事件 |
| Web 工作台 | 展示分析回答、查询结果、图表和工具调用轨迹 |

## 2. 系统架构

```text
                  User
                   │
                   ▼
                Web UI
                   │
             HTTP + SSE
                   │
                   ▼
                FastAPI
                   │
                   ▼
              Agent Runtime
                   │
          LangChain Tool Calling
                   │
                   ▼
               MCP Client
                   │
          MCP Protocol
                   │
                   ▼
            Sales Data MCP Server
                   │
        ┌──────────┼───────────┐
        ▼          ▼           ▼
     Schema     SQL Query   Chart Spec
     Resource     Tool         Tool
        │          │           │
        └──────────┼───────────┘
                   │
                   ▼
              SQLite Sales DB

      SQLite Audit DB
             ▲
             │
      Sessions / Messages
      Runs / Tool Events
```

### 执行流程

1. 用户在 Web 工作台输入自然语言分析问题。
2. FastAPI 接收请求，创建或关联会话，并启动 Agent Run。
3. Agent 根据数据库 Schema 和工具描述选择合适的 MCP Tools。
4. MCP Client 将工具调用请求发送至 Sales Data MCP Server。
5. MCP Server 执行只读 SQL 或字段统计，并返回结构化结果。
6. Agent 根据工具返回结果继续处理，生成最终分析回答。
7. Web 前端通过 SSE 实时展示工具调用状态、查询结果和分析回答。
8. 系统将运行记录与工具事件保存至 SQLite，支持后续查询与追溯。

## 3. 技术栈

| 技术 | 用途 |
|---|---|
| Python 3.11+ | 后端开发 |
| FastAPI | Web API 服务 |
| LangChain | Agent 与 Tool Calling |
| DeepSeek API | 大语言模型及 Function Calling |
| FastMCP | MCP Server 与工具注册 |
| MCP Python SDK | MCP 客户端及协议通信 |
| SQLite | 业务样例数据库与审计数据库 |
| Pydantic | 配置及数据结构校验 |
| SSE | Agent 事件实时推送 |
| HTML / CSS / JavaScript | Web 工作台 |
| Pytest | 自动化测试 |
| Docker Compose | 多服务容器化部署 |

## 4. MCP Tools 与 Resource

项目通过独立 FastMCP Server 对外提供数据访问能力。

### MCP Tools

| Tool | 功能 |
|---|---|
| `list_tables` | 获取数据库表及字段结构 |
| `get_table_schema` | 获取指定表的详细 Schema |
| `run_readonly_sql` | 执行只读 SQL 查询 |
| `profile_column` | 统计字段空值、唯一值、最小值和最大值 |
| `build_chart_spec` | 根据查询结果生成图表配置 |

### MCP Resource

| Resource URI | 功能 |
|---|---|
| `schema://database` | 暴露数据库整体 Schema 信息 |

通过将数据库访问能力封装为独立 MCP Server，实现 Agent 与底层数据服务的解耦。

项目支持两种 MCP 运行模式：

- **Memory 模式**：MCP Server 在应用进程内运行，适合本地开发和快速演示。
- **Streamable HTTP 模式**：MCP Server 独立运行，通过 HTTP 与 Agent 通信，支持多服务部署。

## 5. SQL 安全与权限控制

针对 LLM 生成 SQL 可能带来的数据修改和危险查询问题，项目在 MCP Server 层实现多层安全限制：

1. **语句校验**：仅允许单条 `SELECT` 或 `WITH` 查询。
2. **危险操作拦截**：拒绝 `INSERT`、`UPDATE`、`DELETE`、`DROP`、`ALTER`、`ATTACH`、`PRAGMA` 等操作。
3. **只读连接**：使用 SQLite URI `mode=ro` 打开业务数据库。
4. **查询限制**：启用 `PRAGMA query_only = ON`。
5. **Authorizer 校验**：通过 SQLite Authorizer 拒绝不允许的数据库操作。
6. **结果行数限制**：默认最多返回 200 行。
7. **执行超时控制**：通过 SQLite Progress Handler 限制查询时间。
8. **运行审计**：记录 SQL、工具参数、执行状态、结果和耗时。

安全策略在服务端执行，不依赖 Prompt 对模型行为进行约束。

## 6. Agent Trace 与运行记录

项目将 Agent 的每次执行抽象为独立 Run，并持久化以下信息：

- 用户分析问题
- Agent 最终回答
- 工具调用顺序
- 工具名称与输入参数
- 工具返回结果
- 执行状态与耗时
- 创建及完成时间

审计数据使用 SQLite 保存，主要包括：

| 数据表 | 作用 |
|---|---|
| `sessions` | 会话信息 |
| `messages` | 用户与 Agent 消息 |
| `runs` | Agent 运行记录 |
| `tool_events` | 工具调用事件 |

通过 `/api/runs/{run_id}` 可以查询一次运行的完整记录，便于追踪工具选择、SQL 执行和运行异常。

## 7. Web 工作台

Web 工作台提供以下交互能力：

- 自然语言输入与分析回答展示
- 历史会话列表及会话管理
- 示例分析问题
- MCP 服务连接状态
- 工具调用过程及执行耗时展示
- SQL 查询结果表格
- 分析图表展示
- Agent Trace 运行轨迹查看

## 8. 快速开始

### 8.1 环境要求

- Python 3.11 或更高版本
- pip
- Git

### 8.2 克隆项目

```bash
git clone https://github.com/Theasux/mcp-analyst.git
cd mcp-analyst
```

### 8.3 创建虚拟环境

Windows PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Linux / macOS：

```bash
python -m venv .venv
source .venv/bin/activate
```

### 8.4 安装依赖

```bash
python -m pip install -r requirements.txt
```

### 8.5 配置环境变量

复制环境变量模板：

Windows PowerShell：

```powershell
Copy-Item .env.example .env
```

Linux / macOS：

```bash
cp .env.example .env
```

默认配置：

```env
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat

APP_ENV=development
APP_HOST=127.0.0.1
APP_PORT=8000
LOG_LEVEL=INFO

ALLOW_DEMO_MODE=true

MCP_MODE=memory
MCP_SERVER_URL=http://127.0.0.1:8766/mcp
MCP_TIMEOUT_SECONDS=30

AGENT_MAX_STEPS=6
SQL_MAX_ROWS=200
SQL_TIMEOUT_SECONDS=5
```

### 8.6 构建电商样例数据库

```bash
python scripts/build_sales_db.py
```

该脚本会生成 `data/sales.db`，包含订单、客户、商品、渠道、退款、库存和营销投放等 8 张业务表。

**注意：重新执行数据库构建脚本会重建样例数据库，覆盖已有的 `data/sales.db`。**

### 8.7 启动服务

```bash
uvicorn app.main:app --reload
```

访问：

| 服务 | 地址 |
|---|---|
| Web 工作台 | http://127.0.0.1:8000 |
| FastAPI 文档 | http://127.0.0.1:8000/docs |
| 健康检查 | http://127.0.0.1:8000/api/health |

默认使用 `MCP_MODE=memory`，无需单独启动 MCP Server。

## 9. DeepSeek Function Calling 模式

在 `.env` 中配置：

```env
DEEPSEEK_API_KEY=你的API_KEY
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
MCP_MODE=memory
```

重启 FastAPI 服务即可启用 LLM 模式。

Agent 使用 LangChain `ChatOpenAI` 兼容接口连接 DeepSeek，通过 `bind_tools()` 注册 MCP 工具对应的 LangChain Tools，并在 Agent Loop 中完成工具选择、执行和结果回传。

当工具执行发生异常时，错误结果会返回给模型，模型可以在后续调用中调整工具参数或 SQL；整个过程受最大 Agent 调用步数限制。

### 演示模式与 LLM 模式

| 模式 | 工作方式 |
|---|---|
| Demo 模式 | 使用本地关键词匹配和预设 SQL 模板，调用 MCP Tools 查询样例数据库 |
| LLM 模式 | 使用 DeepSeek Function Calling，由模型根据用户问题选择工具并生成调用参数 |

未配置 `DEEPSEEK_API_KEY` 时，只要 `ALLOW_DEMO_MODE=true`，项目仍然可以运行和展示 MCP 工具调用及 SQL 查询结果，但不会进行 DeepSeek 自然语言推理。

## 10. 独立运行 MCP HTTP Server

默认 Memory 模式下，MCP Server 与 FastAPI 在同一进程内运行。

如需使用独立 MCP 服务，可以切换为 Streamable HTTP 模式。

终端 1：启动 MCP Server。

```bash
python -m mcp_servers.sales_server --transport http --host 127.0.0.1 --port 8766
```

终端 2：修改 `.env`：

```env
MCP_MODE=http
MCP_SERVER_URL=http://127.0.0.1:8766/mcp
```

然后启动 FastAPI：

```bash
uvicorn app.main:app --reload
```

## 11. API 接口

| 方法 | 路径 | 功能 |
|---|---|---|
| GET | `/api/health` | 查询应用、LLM 和 MCP 状态 |
| GET | `/api/tools` | 获取 MCP 工具列表及参数 Schema |
| GET | `/api/sample-questions` | 获取示例问题 |
| POST | `/api/chat/stream` | 发起 SSE Agent 分析任务 |
| GET | `/api/sessions` | 获取会话列表 |
| POST | `/api/sessions` | 创建会话 |
| GET | `/api/sessions/{id}` | 获取会话详情 |
| DELETE | `/api/sessions/{id}` | 删除会话 |
| GET | `/api/runs/{id}` | 获取运行记录和工具轨迹 |

SSE 事件包括：

```text
session
run
tool_start
tool_result
delta
done
error
```

## 12. 自动化测试

运行：

```bash
python -m pytest
```

当前项目记录的测试结果：

```text
13 passed
```

测试覆盖：

- SQL 写操作拦截
- 多 SQL 语句拦截
- SQL 查询结果行数限制
- SQLite 只读查询
- MCP 工具调用
- 真实样例数据查询
- API 健康检查
- SSE Agent 运行
- 会话持久化
- 工具调用轨迹持久化

## 13. MCP 工具级评测

运行：

```bash
python eval/run_eval.py
```

评测报告生成于：

```text
eval/latest_report.json
```

当前记录的评测结果：

| 指标 | 结果 |
|---|---:|
| 测试用例 | 10 |
| SQL 执行成功率 | 100% |
| 预期结果命中率 | 100% |
| 平均执行延迟 | 约 21 ms |

**评测说明：** 当前评测基于 10 条合成数据上的 MCP SQL 工具调用用例，主要验证 SQL 执行成功情况、预期结果关键词命中情况和工具执行延迟，不代表真实业务环境下的 Agent 端到端准确率。

## 14. Docker 部署

项目提供 Dockerfile 和 Docker Compose 配置。

首先准备环境变量文件：

```bash
cp .env.example .env
```

启动服务：

```bash
docker compose up --build
```

Compose 将启动两个服务：

| 服务 | 作用 |
|---|---|
| `mcp-server` | 独立 FastMCP HTTP 服务 |
| `app` | FastAPI 后端与 Web 工作台 |

访问：

```text
http://localhost:8000
```

## 15. 项目结构

```text
mcp-analyst/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── container.py
│   ├── mcp_client.py
│   ├── agent/
│   │   ├── runtime.py
│   │   └── prompts.py
│   ├── api/
│   │   ├── chat.py
│   │   ├── sessions.py
│   │   └── meta.py
│   ├── db/
│   │   └── audit.py
│   ├── schemas/
│   └── static/
├── mcp_servers/
│   ├── sales_server.py
│   └── sql_guard.py
├── scripts/
│   └── build_sales_db.py
├── eval/
│   ├── cases.jsonl
│   └── run_eval.py
├── tests/
├── docs/
│   ├── PROJECT_REPORT.md
│   └── STAGES.md
├── data/
├── .env.example
├── requirements.txt
├── pyproject.toml
├── Dockerfile
├── docker-compose.yml
└── README.md
```

## 16. 当前限制与后续改进

当前版本主要用于电商数据分析场景的功能验证，仍存在以下限制：

- 使用合成电商数据，尚未接入真实业务数据库。
- 当前仅支持只读数据分析，不支持数据写入和人工审批流程。
- 尚未实现用户认证、会话级权限和行级数据权限。
- DeepSeek 在线 Function Calling 需要配置有效 API Key 才能运行。
- 当前图表使用轻量级前端渲染，尚未实现完整 BI 分析能力。
- 工具级评测规模有限，后续需要补充 Agent 规划、SQL 正确性、工具选择和回答事实性评测。

后续计划：

- 扩展多数据源 MCP Server。
- 增加数据库访问权限与用户隔离。
- 完善复杂分析任务的规划与执行。
- 扩展 Agent 运行监控和异常恢复机制。
- 建立覆盖工具调用、SQL 生成和最终回答的评测体系。

## 17. 相关文档

- [项目技术报告](docs/PROJECT_REPORT.md)
- [开发阶段与验证记录](docs/STAGES.md)

---

**Keywords:** Python · FastAPI · LangChain · DeepSeek · MCP · FastMCP · Function Calling · SQLite · SQL Safety · Agent Trace · SSE · Docker