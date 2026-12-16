# MCP Analyst 项目技术报告

## 1. 项目概述

MCP Analyst 是一个面向电商经营数据分析的可审计 Agent。用户通过自然语言提出数据分析需求，Agent 借助 MCP Client 连接独立的 Sales Data MCP Server，完成数据库结构发现、只读 SQL 查询、字段统计和图表配置生成。

系统通过 FastAPI 提供 Web 服务，使用 SSE 推送运行状态和工具调用过程，并将会话、运行记录及工具事件持久化到 SQLite 审计数据库。

项目主要实现以下能力：

- **自然语言数据分析：** 将用户提出的分析需求转化为数据库查询和结果分析任务。
- **MCP 工具调用：** 通过独立 MCP Server 暴露数据库操作能力，实现 Agent 与数据服务解耦。
- **SQL 安全控制：** 限制查询类型、执行权限、返回行数和运行时间。
- **运行过程审计：** 记录 Agent 运行状态、工具参数、执行结果和耗时。
- **流式交互：** 通过 SSE 向 Web 前端推送回答内容和工具执行事件。

## 2. 系统架构

### 2.1 整体架构

```text
                    Web UI
                      |
                   FastAPI
                      |
                 Agent Runtime
                      |
               LangChain Agent
                      |
                MCP Client
                      |
             Sales Data MCP Server
                      |
                SQLite Sales DB

              SQLite Audit DB
                      |
        Sessions / Messages / Runs
                 / Tool Events
```

系统主要分为以下几个模块：

| 模块 | 主要职责 |
|---|---|
| Web UI | 用户交互、数据表格、图表及运行轨迹展示 |
| FastAPI | 提供 HTTP API 和 SSE 流式接口 |
| Agent Runtime | 管理 Agent 执行过程、消息和工具调用 |
| LangChain Agent | 根据用户需求选择和调用工具 |
| MCP Client | 发现 MCP Tools 和 Resources，并执行工具调用 |
| MCP Server | 提供数据库查询、字段统计和图表配置能力 |
| Sales DB | 存储电商模拟业务数据 |
| Audit DB | 持久化会话、消息、运行记录和工具事件 |

### 2.2 数据库设计

项目使用 SQLite 构建电商模拟业务数据库，覆盖订单、客户、商品、渠道、退款、库存和广告投放等业务数据。

另外使用独立的 SQLite 数据库保存 Agent 审计信息，将业务数据与运行记录分开管理。

## 3. MCP 服务设计

### 3.1 MCP Server

项目使用 FastMCP 构建独立的 Sales Data MCP Server，通过 MCP 协议向 Agent 提供数据库操作能力。

当前实现了以下 Tools：

| Tool | 功能 |
|---|---|
| `list_tables` | 获取数据库中的数据表列表 |
| `get_table_schema` | 获取指定数据表的结构信息 |
| `run_readonly_sql` | 执行只读 SQL 查询 |
| `profile_column` | 对指定字段进行统计分析 |
| `build_chart_spec` | 根据查询结果生成图表配置 |

### 3.2 MCP Resource

项目通过 `schema://database` Resource 暴露数据库 Schema，为 Agent 提供数据库结构上下文。

Tool 和 Resource 在系统中的用途不同：

- Tool 用于执行具体操作，例如查询数据和统计字段。
- Resource 用于提供可读取的信息，例如数据库结构。

### 3.3 MCP 传输方式

项目支持两种运行模式：

- **Memory 模式：** 在应用进程内使用内存方式连接 MCP 服务，减少本地启动和部署成本。
- **Streamable HTTP 模式：** 将 MCP Server 作为独立服务运行，通过 HTTP 与 Agent 通信。

这种设计使 MCP 服务可以在应用内部调用，也可以独立部署。

## 4. Agent 执行流程

项目基于 LangChain 和 DeepSeek Function Calling 实现 Agent 工具调用流程。

主要执行过程如下：

1. 接收用户输入，并读取当前会话历史消息。
2. 将用户需求、历史消息和可用工具信息传递给模型。
3. 模型根据任务生成结构化工具调用请求。
4. Agent 根据工具名称和参数执行对应操作。
5. LangChain Tool 通过 MCP Client 调用 MCP Server。
6. MCP Server 执行数据库查询或其他操作，并返回结果。
7. Agent 将工具结果交还模型，继续分析或生成最终回答。
8. 将本次运行过程和工具事件写入审计数据库。

Agent 的工具执行由 MCP Server 提供，业务数据库操作与 Agent Runtime 保持相对独立。

## 5. SQL 安全机制

由于 Agent 可以根据自然语言生成 SQL，项目在数据库查询层增加了多层安全限制，避免模型生成的查询执行写入或其他危险操作。

当前实现的安全措施包括：

| 安全措施 | 实现方式 |
|---|---|
| 查询类型限制 | 只允许单条 `SELECT` 或 `WITH` 查询 |
| SQL 语句检查 | 拒绝写操作及危险 SQL 语句 |
| 数据库只读连接 | 使用 SQLite URI `mode=ro` |
| 查询权限限制 | 设置 `PRAGMA query_only = ON` |
| 操作级拦截 | 使用 SQLite Authorizer 拒绝写操作 |
| 返回行数限制 | 限制单次查询的最大返回行数 |
| 查询超时控制 | 使用 SQLite Progress Handler 控制执行时间 |
| 执行过程记录 | 将 SQL 和执行事件写入审计记录 |

这些限制在 SQL 执行层实施，而不是仅依赖模型提示词约束。

## 6. Agent Trace 与审计记录

项目使用 SQLite 持久化 Agent 运行过程，主要涉及以下数据：

| 数据表 | 记录内容 |
|---|---|
| `sessions` | 用户会话信息 |
| `messages` | 会话中的消息记录 |
| `runs` | 每次 Agent 运行的状态和结果 |
| `tool_events` | 工具调用参数、执行状态、结果及耗时 |

通过运行记录和工具事件，可以查看一次任务从用户输入到工具执行、结果返回的过程。

系统还提供 `/api/runs/{id}` 接口，用于获取指定运行记录。

## 7. Web 服务与流式交互

项目使用 FastAPI 构建后端服务，通过 SSE 实现服务端向浏览器推送运行事件。

当前实现的 SSE 事件类型包括：

- `session`：会话信息
- `run`：运行信息
- `tool_start`：工具开始执行
- `tool_result`：工具执行结果
- `delta`：模型回答片段
- `done`：任务完成
- `error`：执行错误

Web 工作台用于展示用户问题、Agent 回答、SQL 查询结果、图表以及工具调用轨迹。

## 8. 测试与评估

### 8.1 自动化测试

项目使用 Pytest 编写自动化测试。

当前记录的测试结果：

- 自动化测试：13 项通过。
- MCP 内存模式测试通过。
- Streamable HTTP MCP 模式测试通过。
- 健康检查、工具发现、SSE 对话和 SQL 查询等功能完成冒烟测试。

### 8.2 MCP 工具评测

项目建立了包含 10 条测试用例的 MCP 工具级评测集，主要评估 SQL 工具执行情况和查询结果是否符合预期。

当前评测结果：

| 评估指标 | 结果 |
|---|---:|
| 测试用例数 | 10 |
| SQL 执行成功率 | 100% |
| 预期结果命中率 | 100% |
| 平均执行延迟 | 约 21 ms |

评测结果仅反映当前合成数据集上的 MCP 工具级执行表现，不代表 Agent 在任意自然语言任务上的端到端准确率。

DeepSeek 在线 Function Calling 需要配置真实 API Key 后进行验证。

## 9. 当前限制与后续改进

### 9.1 当前限制

- 当前业务数据库使用模拟数据，尚未接入真实电商业务数据库。
- 暂未实现用户身份认证和行级数据权限控制。
- 当前 SQL 查询仅支持只读操作。
- DeepSeek 在线模型调用依赖有效 API Key。
- 图表展示采用轻量化实现，复杂可视化能力仍有提升空间。
- 当前评测集规模较小，尚不足以全面评价 Agent 的复杂任务处理能力。

### 9.2 后续改进方向

- 支持接入更多数据源和不同类型的 MCP Server。
- 增加用户身份认证、工具权限管理和数据访问隔离。
- 扩展复杂分析任务的规划与执行能力。
- 完善异常处理、重试机制和运行监控。
- 扩大评测数据集，增加工具选择准确率、SQL 正确率和回答事实性等指标。

## 10. 项目目录

```text
mcp-analyst/
├── app/
│   ├── agent/          # Agent Runtime 与提示词
│   ├── api/            # FastAPI 接口
│   ├── db/             # 审计数据库
│   ├── schemas/        # 数据结构定义
│   ├── static/         # Web 前端
│   ├── config.py       # 配置管理
│   ├── container.py    # 依赖装配
│   ├── main.py         # 应用入口
│   └── mcp_client.py   # MCP Client
├── mcp_servers/
│   ├── sales_server.py # Sales Data MCP Server
│   └── sql_guard.py    # SQL 安全控制
├── scripts/            # 数据库构建脚本
├── eval/               # MCP 工具评测
├── tests/              # 自动化测试
├── docs/               # 项目技术文档
├── data/               # 模拟业务数据
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

## 11. 相关文档

- `README.md`：项目介绍、环境配置、启动方式和接口说明。
- `docs/STAGES.md`：项目开发阶段与实现记录。
- `docs/PROJECT_REPORT.md`：系统架构、核心实现、测试评估与后续改进方向。