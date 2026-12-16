# MCP Analyst 项目交付总结与面试八股

## 1. 项目定位

MCP Analyst 是一个面向电商经营分析的**可审计数据 Agent**。用户用自然语言提问，Agent 通过独立 MCP Server 读取业务数据库、执行只读 SQL、生成图表，并把工具参数、执行状态、耗时和结果保存到审计库。

项目目标不是做一个普通聊天框，而是解决：

- 业务人员不会写 SQL
- 临时分析依赖数据团队
- 传统 BI 只能回答预设问题
- 直接使用 LLM 无法访问真实数据
- 查询过程不可追溯
- Agent 工具调用缺少权限与安全边界

## 2. STAR 总结

### Situation

原项目是一个文档 RAG 教学 Demo，和大量知识库问答项目同质化严重，无法充分体现 Agent、MCP、工具调用和工程审计能力。

### Task

将项目重构为工具驱动的数据分析 Agent，要求具备真实业务数据、独立 MCP 服务、Function Calling、SQL 安全、可追溯运行记录和可展示的 Web 工作台。

### Action

- 构建电商样例数据库，覆盖订单、客户、商品、渠道、退款、库存和投放数据
- 使用 FastMCP 构建独立 Sales Data MCP Server
- 暴露工具：`list_tables`、`get_table_schema`、`run_readonly_sql`、`profile_column`、`build_chart_spec`
- 通过 `schema://database` Resource 暴露数据库 Schema
- 实现 LangChain ChatOpenAI + DeepSeek Function Calling Agent Loop
- 支持内存 MCP 传输与 Streamable HTTP 跨进程传输
- 使用 SSE 向 Web 前端推送工具开始、工具结果、回答片段和完成事件
- 使用 SQLite 保存会话、消息、运行记录和工具事件
- 实现只读 SQL 多层防护
- 构建 Web 工作台，展示表格、图表、运行状态和 Agent Trace
- 增加 pytest 测试和 MCP 工具级评测

### Result

- 13 项自动化测试通过
- 10 条 MCP 工具评测全部执行成功，预期结果率 1.0，平均延迟约 21 ms
- 内存 MCP 模式通过
- Streamable HTTP MCP 模式通过
- 健康检查、工具发现、SSE 对话、真实 SQL 查询和 Web 首页冒烟测试通过
- 无 DeepSeek Key 时仍可通过真实 MCP 查询完成演示
- DeepSeek 在线 Function Calling 需填写真实 Key 后验证

## 3. 系统架构

```text
Web UI
  → FastAPI
  → Agent Runtime
  → MCP Client
  → Sales Data MCP Server
  → SQLite Sales DB
```

审计链路：

```text
Agent Run
  → sessions
  → messages
  → runs
  → tool_events
```

## 4. 核心技术说明

### MCP 和普通 Function Calling 的区别

普通 Function Calling 通常是模型在应用进程内调用 Python 函数。MCP 把这些能力拆成独立 Server，通过标准协议暴露 Tools、Resources 和 Prompts，支持跨进程、跨语言和跨应用复用。

本项目中，工具执行在独立 MCP Server 中，Agent 只通过 MCP Client 发现和调用工具。

### MCP Tool 与 Resource

- Tool：执行动作，例如运行 SQL、统计字段、生成图表
- Resource：提供上下文，例如数据库 Schema
- Prompt：可复用的提示模板

### MCP 传输方式

- stdio：本地子进程，适合作桌面客户端和单机工具
- Streamable HTTP：适合部署 Web 服务
- SSE：较旧的远程传输方式

本项目本地默认使用内存传输降低启动成本，部署模式使用 Streamable HTTP。

### Agent Loop

1. 用户提出问题
2. 系统添加历史消息
3. DeepSeek 输出工具调用请求
4. Agent 校验并调用对应 LangChain Tool
5. Tool 再通过 MCP 调用独立 Server
6. 工具结果写回消息列表
7. 模型继续推理或生成最终回答
8. 所有工具事件写入审计库

### SQL 安全

本项目采用多层防护：

1. 只允许单条 SELECT/WITH
2. 关键字黑名单拒绝写操作
3. SQLite URI `mode=ro`
4. `PRAGMA query_only = ON`
5. SQLite authorizer 拒绝写动作
6. 最大返回行数限制
7. progress handler 查询超时
8. 所有 SQL 写入审计记录

## 5. 高频面试题

### 1. 为什么用 MCP，不直接写 Tool？

直接写 Tool 适合简单应用；MCP 的优势是标准化、解耦和跨应用复用。数据分析服务可以独立部署，Agent 通过协议发现工具，不必与数据库代码耦合。

### 2. Tool 和 Resource 有什么区别？

Tool 有副作用或执行动作，Resource 提供可读取的上下文。例如 `run_readonly_sql` 是 Tool，`schema://database` 是 Resource。

### 3. Function Calling 的过程是什么？

模型根据工具名称、描述和参数 Schema 生成结构化调用请求。应用执行工具后，把结果作为 ToolMessage 返回给模型继续推理。

### 4. 如何防止 Agent 执行写 SQL？

文本白名单、只读连接、query_only、authorizer、行数限制和超时同时使用，不能只依赖 Prompt。

### 5. 为什么不能只让 LLM 回答？

LLM 不知道实时数据库字段和数据。它无法稳定执行 SQL、验证结果或提供可复现证据。Agent 的价值来自真实工具执行。

### 6. 如何保证结果可追溯？

保存 run、question、status、answer、工具名称、参数、返回结果、耗时和时间戳，并提供 `/api/runs/{id}` 接口。

### 7. SSE 和 WebSocket 有什么区别？

SSE 是 HTTP 上的单向服务端推送，适合流式回答和任务进度；WebSocket 是双向协议，适合实时协作和交互要求更高的场景。

### 8. 为什么使用 SQLite？

作品集阶段 SQLite 零部署、事务可靠、便于复现。生产可迁移 PostgreSQL，并把审计数据与业务数据隔离。

### 9. 如何评估这个 Agent？

当前评测分为：
- SQL 执行成功率
- 预期结果命中率
- 工具调用次数
- 平均延迟
- 后续可增加 SQL 正确率、回答事实性和工具选择准确率

### 10. 当前项目的局限是什么？

- 样例库为合成数据
- 未做用户登录与行级权限
- 未实现写操作审批队列
- DeepSeek 在线调用需要真实 Key 验证
- 图表渲染为轻量实现

## 6. 简历描述

> **MCP Analyst｜基于 MCP 与 Function Calling 的可审计数据分析 Agent**
>
> - 使用 FastMCP 构建独立数据服务，暴露 Schema Resource 和只读 SQL、字段分析、图表生成等 MCP Tools，支持内存与 Streamable HTTP 两种传输方式。
> - 基于 LangChain 与 DeepSeek 实现 Function Calling Agent Loop，完成数据表发现、SQL 查询、错误修正、结果分析和图表生成。
> - 设计多层 SQL 安全机制，通过 SQL 白名单、只读连接、SQLite authorizer、行数限制和超时控制避免写操作与危险查询。
> - 使用 FastAPI + SSE 构建 Web 分析工作台，实时展示工具轨迹、SQL 结果表和动态图表；使用 SQLite 持久化会话、运行记录与工具事件。
> - 13 项自动化测试通过，10 条 MCP 工具级评测执行成功率与预期结果率均为 1.0。

## 7. 面试 60 秒介绍

> 这个项目是一个可审计的数据分析 Agent。用户用自然语言提问，DeepSeek 会先通过 MCP 发现数据库 Schema，再调用只读 SQL 工具查询真实数据，最后生成图表和分析结论。工具执行不是直接写在 Agent 里，而是由独立 FastMCP Server 提供，支持内存和 Streamable HTTP 两种传输。为了保证安全，我用了 SQL 白名单、只读连接、SQLite authorizer、行数限制和超时控制。每次运行的工具参数、结果和耗时都会写入 SQLite 审计库。项目通过了 13 项测试，HTTP MCP 模式也做了跨进程验证。
