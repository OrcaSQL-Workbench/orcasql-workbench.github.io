# ArkDB 开发者手册

ArkDB 是面向 HarmonyOS 应用的原生 ArkTS 数据库驱动集合。目前提供 `@arkdb/mysql` 与 `@arkdb/postgres` 两个独立驱动包：每个驱动都以一个自包含 HAR 分发（内置共享核心代码），运行时不依赖 OrcaSQL Workbench、Node.js、WebView 或原生数据库客户端。

当前文档适用于 `@arkdb/mysql` 1.1.0 与 `@arkdb/postgres` 1.0.0。两个驱动的指南与参考页各自独立维护；接入 MySQL 请从[下载与快速接入](Getting-Started.md)开始，接入 PostgreSQL 请从 [PostgreSQL 下载与快速接入](PostgreSQL-Getting-Started.md)开始，需要在 Worker 中管理连接或同时集成两个驱动时请阅读 [Worker 集成](Worker-Integration.md)。

想先理解两个驱动如何共享核心契约与执行链路，可以从[总览架构与源码导读](Architecture.md)查看模块边界、查询链路和独立取消机制。

## 当前提供什么

| 项目 | 说明 |
| --- | --- |
| 驱动包 | `@arkdb/mysql` 1.1.0 与 `@arkdb/postgres` 1.0.0，各自为一个内置共享核心代码的自包含 HAR |
| 目标平台 | HarmonyOS 6.1.1 / API 24，`tablet` 和 `2in1` |
| 下载 | [MySQL 1.1.0 发布页](https://github.com/OrcaSQL-Workbench/ArkDB/releases/tag/mysql-v1.1.0)、[PostgreSQL 1.0.0 发布页](https://github.com/OrcaSQL-Workbench/ArkDB/releases/tag/pgsql-v1.0.0) |
| MySQL（`@arkdb/mysql` 1.1.0） | 文本与预处理查询、命名参数、批处理、受限多行 INSERT、流式结果、只读游标、长参数、存储过程、事务、截止时间、取消、会话重置、元数据和服务器指标 |
| PostgreSQL（`@arkdb/postgres` 1.0.0） | 协议 3.0 启动、TCP/TLS（默认 `VERIFY_FULL`）、`SCRAM-SHA-256`/MD5/显式明文认证、简单查询、`$1..$N` 参数化查询、简单与 portal 流式结果、回调与显式事务/保存点、schema 切换、`CancelRequest` 取消、语句超时和目录元数据（不支持服务器指标） |

## 按任务阅读

### 开始使用

- [Worker 集成](Worker-Integration.md)：注册 Worker，传递消息，安排连接与页面生命周期，以及同时集成多个驱动 HAR 时的共存边界。

### MySQL 驱动

- [下载与快速接入](Getting-Started.md)：下载、校验和安装 `@arkdb/mysql` HAR，完成第一次查询。
- [连接配置与 TLS](Connections.md)：定义主机、端口、数据库和账号，连接、检查、重置会话并关闭，使用系统信任或自定义证书。
- [查询、结果与流式读取](Queries.md)：分别运行建表和 CRUD 示例，读取结果，保留数值精度，处理多个结果集。
- [预处理与高级执行](Advanced-Execution.md)：使用类型化参数、命名参数、批处理、受限多行 INSERT、只读服务端游标、长参数和存储过程。
- [有界流式读取](Streaming.md)：逐块处理结果，限制内存占用，处理截断。
- [事务](Transactions.md)：提交、回滚，以及同时保留操作和清理错误。
- [取消与超时](Cancellation-and-Timeouts.md)：取消正在执行的查询，区分取消请求和实际执行结果。
- [元数据与服务器指标](Metadata-and-Metrics.md)：读取对象结构和监控数据。
- [公共接口与错误处理](API-Reference.md)：查找 MySQL 工厂、连接、元数据、指标和可选能力接口。
- [配置参考](Configuration-Reference.md)：MySQL 连接、TLS、查询与高级执行选项的默认值及限制。
- [数据类型与结果](Data-Types-and-Results.md)：MySQL 值类型、列信息、结果集和会话状态。
- [错误与日志](Errors-and-Logging.md)：MySQL 错误分类、服务器错误码和日志设置。
- [兼容性与升级](Compatibility-and-Upgrading.md)：`@arkdb/mysql` 版本、平台要求、已知限制和 HAR 升级。

### PostgreSQL 驱动

- [PostgreSQL 下载与快速接入](PostgreSQL-Getting-Started.md)：下载、校验和安装 `@arkdb/postgres` HAR，完成第一次查询。
- [PostgreSQL 连接配置与 TLS](PostgreSQL-Connections.md)：配置主机、端口、数据库、默认 `VERIFY_FULL` TLS、认证方式与 `SET search_path` schema 切换。
- [PostgreSQL 查询、参数与流式读取](PostgreSQL-Queries-and-Streaming.md)：执行简单查询、`$1..$N` 类型化参数查询、标识符转义与有界 portal 流式读取。
- [PostgreSQL 事务、取消与超时](PostgreSQL-Transactions-and-Cancellation.md)：使用回调事务与保存点、处理 `failed_transaction`、发送独立 `CancelRequest` 和配置 `statementTimeoutMs`。
- [PostgreSQL 元数据](PostgreSQL-Metadata.md)：通过 `features.metadata` 读取当前数据库的 catalog、schema、表、视图、例程、触发器、列、索引与外键。
- [PostgreSQL 接口与配置参考](PostgreSQL-API-and-Configuration.md)：查阅 `@arkdb/postgres` 全部公开导出、配置默认值与校验规则。
- [PostgreSQL 数据类型、错误与兼容性](PostgreSQL-Types-Errors-and-Compatibility.md)：查阅 OID 解码规则、`PostgresError`、日志脱敏、双 HAR 边界与 1.0.0 验证清单。

### 故障排查

[故障排查与问题反馈](Troubleshooting.md)按安装、Worker、连接、证书、认证、查询和取消现象列出 MySQL 与 PostgreSQL 的检查方法。

### 源码与构建

- [总览架构与源码导读](Architecture.md)：理解共享核心、`mysql` 与 `pgsql` 分层、协议与传输以及独立取消链路，定位源码入口。
- [构建、示例与发行](Building-and-Releasing.md)：按驱动自行编译 HAR、运行单/双 HAR 示例或维护发行。普通应用接入不需要这些步骤。

## 接入前的边界

- 应用负责 Worker、连接池（如需要）、凭据保管和连接清理。驱动不会自动重连或重放 SQL。
- 同一连接一次只能执行一个操作；请依次 `await` 查询、事务、元数据和指标调用。
- 明确核对各驱动的 TLS 默认策略：`@arkdb/mysql` 默认 `PREFERRED`（允许回退明文，新接入建议显式改为 `VERIFY_IDENTITY`）；`@arkdb/postgres` 默认 `VERIFY_FULL`（验证证书链与主机名，不静默降级）。
- 不可信值使用参数化查询（MySQL 预处理/命名参数/`insertRows`，PostgreSQL `$1..$N` 参数化执行）；标识符使用对应驱动的 `quoteMySqlIdentifier()` / `quotePostgresIdentifier()`，不要拼接进 SQL 文本。
- 同时安装 `@arkdb/mysql` 与 `@arkdb/postgres` 时，两个 HAR 各自内置核心构造器，`instanceof` 判断为包内局部，见 [Worker 集成](Worker-Integration.md#同时集成多个驱动-har)。
- 连接断开、等待超时或取消请求返回，都不能单独证明写入没有发生。

## 源码、示例与反馈

[ArkDB 仓库](https://github.com/OrcaSQL-Workbench/ArkDB)提供驱动源码与发布包：

- [MySQL 1.1.0 Worker 示例](https://github.com/OrcaSQL-Workbench/ArkDB/tree/mysql-v1.1.0/examples/mysql-client)
- [PostgreSQL 1.0.0 Worker 示例](https://github.com/OrcaSQL-Workbench/ArkDB/tree/pgsql-v1.0.0/examples/postgres-client)
- [双 HAR 共存与隔离示例](https://github.com/OrcaSQL-Workbench/ArkDB/tree/pgsql-v1.0.0/examples/dual-har-client)

Workbench 本身的使用方法在[用户文档](https://orcasql-workbench.github.io/docs/)中。

驱动问题请提交到 [ArkDB Issues](https://github.com/OrcaSQL-Workbench/ArkDB/issues)。需要准备哪些信息，见[问题反馈](Troubleshooting.md#提交问题时附上什么)。不要提交密码、私钥或客户数据。
