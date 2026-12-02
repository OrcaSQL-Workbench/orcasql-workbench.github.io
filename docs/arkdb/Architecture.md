# 总览架构与源码导读

ArkDB 是 HarmonyOS 应用中的原生 ArkTS 数据库驱动集合，目前包含 `@arkdb/mysql` 与 `@arkdb/postgres` 两个驱动。驱动负责建立连接、编码协议消息和解析结果；SQL 执行与数据存储仍由远端数据库服务器完成。

下图对应 [`@arkdb/mysql` 1.1.0 源码](https://github.com/OrcaSQL-Workbench/ArkDB/tree/mysql-v1.1.0)与 [`@arkdb/postgres` 1.0.0 源码](https://github.com/OrcaSQL-Workbench/ArkDB/tree/pgsql-v1.0.0)。图中的 `core`、`mysql` 与 `pgsql` 是源码目录；打包交付时，每个驱动都会将共享核心嵌入各自的自包含 HAR 中。

## 总览图

网站在此处提供缩放、节点查找、关系与源码查看以及图片导出，也可以[独立打开交互图](https://orcasql-workbench.github.io/arkdb/architecture/explore/)。Wiki、打印和禁用 JavaScript 时保留静态图。

![ArkDB 双驱动总览架构：宿主通过各自工厂调用 MySQL 与 PostgreSQL 连接、协议分帧与 TCP/TLS；core 分别嵌入两个自包含 HAR，取消分别使用独立控制会话（KILL QUERY）或独立 CancelRequest 连接。](assets/arkdb-architecture.svg)

[打开 SVG 原图](assets/arkdb-architecture.svg)可缩放阅读。绿色实线箭头是主要调用链路，粉色虚线箭头是独立取消控制链路，紫色虚线表示对共享核心 `core` 的实现与内置关系；调用的响应沿原链路反向返回。共享核心不是单独的进程或安装包，图中汇总绘制了两条指向 `core` 的依赖线。

两条取消路径都使用独立连接与 socket，不与正在等待结果的查询会话共用同一条 TCP/TLS 连接。图中的 Worker 由宿主选择、创建和清理，不是驱动自动开启的后台服务。

## 模块分工与源码入口

### 共享核心 `core`

| 模块 | 负责什么 | 源码入口 |
| --- | --- | --- |
| 公共契约与模型 | 定义最小连接接口、可选能力容器、查询预算、流式汇总、类型化错误、截止时间与日志接口，不包含具体数据库协议细节。 | [`core/Index.ets`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/core/Index.ets)、[`DbConnection`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/core/src/main/ets/connection/DbConnection.ets) |
| 单 HAR 交付闭包 | 打包所选驱动时，将 `core` 与驱动源码装入同一个临时交付模块并编译为一个自包含 HAR。 | [`delivery-workspace.mjs`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/tools/workspace/delivery-workspace.mjs) |

### MySQL 驱动（`@arkdb/mysql` 1.1.0）

| 模块 | 负责什么 | 源码入口 |
| --- | --- | --- |
| 公共入口与工厂 | 导出稳定名称与 1.1.0 可选能力；工厂创建连接、元数据接口和服务器指标接口。 | [`mysql/Index.ets`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/mysql-v1.1.0/mysql/Index.ets)、[`MySqlDriverFactory`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/mysql-v1.1.0/mysql/src/main/ets/mysql/driver/MySqlDriverFactory.ets) |
| 连接、命令门与生命周期 | `MySqlConnection` 与 `MySqlConnectionLifecycle` 管理连接、认证、重置、取消与关闭；`MySqlCommandGate` 串行化单连接操作。 | [`MySqlConnection`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/mysql-v1.1.0/mysql/src/main/ets/mysql/MySqlConnection.ets)、[`MySqlConnectionLifecycle`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/mysql-v1.1.0/mysql/src/main/ets/mysql/connection/MySqlConnectionLifecycle.ets)、[`MySqlCommandGate`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/mysql-v1.1.0/mysql/src/main/ets/mysql/execution/MySqlCommandGate.ets) |
| 握手、命令与结果 | 协商认证插件、升级 TLS；文本查询、预处理、命名参数、批处理、游标与存储过程共用结果预算和类型解码。 | [`HandshakeResponse`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/mysql-v1.1.0/mysql/src/main/ets/mysql/auth/HandshakeResponse.ets)、[`Query.ets`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/mysql-v1.1.0/mysql/src/main/ets/mysql/command/Query.ets)、[`ResultStream`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/mysql-v1.1.0/mysql/src/main/ets/mysql/command/ResultStream.ets)、[`PreparedExecutor`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/mysql-v1.1.0/mysql/src/main/ets/mysql/features/prepared/PreparedExecutor.ets) |
| 协议与传输 | `PacketChannel` 处理 MySQL 数据包分帧；`TcpTransport` 经 HarmonyOS NetworkKit 建立 TCP/TLS 并收发字节。 | [`PacketChannel`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/mysql-v1.1.0/mysql/src/main/ets/mysql/protocol/PacketChannel.ets)、[`TcpTransport`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/mysql-v1.1.0/mysql/src/main/ets/mysql/transport/TcpTransport.ets) |
| 元数据、指标与取消 | 元数据与指标借用现有连接；取消经独立控制连接发送 `KILL QUERY`。 | [`MySqlMetadataProvider`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/mysql-v1.1.0/mysql/src/main/ets/mysql/features/metadata/MySqlMetadataProvider.ets)、[`MySqlServerMetricsProvider`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/mysql-v1.1.0/mysql/src/main/ets/mysql/features/metrics/MySqlServerMetricsProvider.ets)、[`MySqlExecutionController`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/mysql-v1.1.0/mysql/src/main/ets/mysql/execution/MySqlExecutionController.ets) |

### PostgreSQL 驱动（`@arkdb/postgres` 1.0.0）

| 模块 | 负责什么 | 源码入口 |
| --- | --- | --- |
| 公共入口与工厂 | 导出 `@arkdb/postgres` 原生类型与 `Core...` 共享契约；`PostgresDriverFactory` 创建 `PostgresConnection`。 | [`pgsql/Index.ets`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/pgsql/Index.ets)、[`PostgresDriverFactory`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/pgsql/src/main/ets/pgsql/driver/PostgresDriverFactory.ets) |
| 连接、命令门与生命周期 | `PostgresConnection` 与 `PostgresConnectionLifecycle` 管理启动、状态跟踪、`SET search_path` 上下文切换与停用；`PostgresCommandGate` 串行化命令所有权。 | [`PostgresConnection`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/pgsql/src/main/ets/pgsql/PostgresConnection.ets)、[`PostgresConnectionLifecycle`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/pgsql/src/main/ets/pgsql/connection/PostgresConnectionLifecycle.ets)、[`PostgresCommandGate`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/pgsql/src/main/ets/pgsql/execution/PostgresCommandGate.ets) |
| 启动、命令与结果 | `PostgresStartup` 处理 `SSLRequest`、SCRAM-SHA-256/MD5/显式明文认证及参数状态；简单查询、扩展协议与未命名 portal 流式读取共用解码与预算控制。 | [`PostgresStartup`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/pgsql/src/main/ets/pgsql/command/PostgresStartup.ets)、[`PostgresSimpleQuery`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/pgsql/src/main/ets/pgsql/command/PostgresSimpleQuery.ets)、[`PostgresExtendedQuery`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/pgsql/src/main/ets/pgsql/command/PostgresExtendedQuery.ets)、[`PostgresPortalStream`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/pgsql/src/main/ets/pgsql/command/PostgresPortalStream.ets) |
| 协议与传输 | `PostgresMessageChannel` 读写并解析 PostgreSQL 3.0 消息；`PostgresTcpTransport` 封装 NetworkKit TCP/TLS、证书 DER/SAN 解析与主机名校验。 | [`PostgresMessageChannel`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/pgsql/src/main/ets/pgsql/protocol/PostgresMessageChannel.ets)、[`PostgresTcpTransport`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/pgsql/src/main/ets/pgsql/transport/PostgresTcpTransport.ets) |
| 元数据、取消与超时 | 元数据借用现有连接查询 `pg_catalog`（不支持服务器指标）；取消通过独立 TCP/TLS 连接发送 `CancelRequest`，语句截止时间驱动流式与参数化查询超时收敛。 | [`PostgresMetadataProvider`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/pgsql/src/main/ets/pgsql/features/metadata/PostgresMetadataProvider.ets)、[`PostgresExecutionController`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/pgsql/src/main/ets/pgsql/execution/PostgresExecutionController.ets)、[`PostgresStatementDeadline`](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/pgsql/src/main/ets/pgsql/execution/PostgresStatementDeadline.ets) |

## 建立连接时发生什么

两个驱动的工厂方法（`MySqlDriverFactory.create()` / `createConnection()` 与 `PostgresDriverFactory.create()`）都只创建连接对象并快照配置，真正的网络操作从 `connect()` 开始，并由 `ConnectionDeadline` 为整个建连过程共享同一个剩余时间预算。

- **MySQL**：读取服务器初始握手包，取得能力、认证插件和连接 ID；需要 TLS 时发送 `SSLRequest` 并在原地升级 TCP socket，随后完成认证响应与字符集、默认库、自动提交及可选会话参数初始化。
- **PostgreSQL**：当 `ssl.mode !== DISABLED`（默认 `VERIFY_FULL`）时，先发送 `SSLRequest` 并等待服务端单字节回复（仅 `S` 允许升级，不会静默降级），升级 TLS（按所选模式校验服务端身份：`REQUIRED` 仅加密不校验服务端身份，`VERIFY_CA` 校验证书链，`VERIFY_FULL` 同时校验主机名）后再发送 `StartupMessage`（含 `client_encoding = UTF8`），完成 `SCRAM-SHA-256`、`MD5` 或显式启用的明文认证，接收 `ParameterStatus`、`BackendKeyData` 与 `ReadyForQuery` 后进入 `Ready`。

连接失败时两个驱动都不会自动重连或重放命令。TLS 细则见 [MySQL 连接配置与 TLS](Connections.md)与 [PostgreSQL 连接配置与 TLS](PostgreSQL-Connections.md)。

## 查询与结果怎样流动

主链路分别是 `MySqlConnection → 命令实现 → PacketChannel → TcpTransport → MySQL` 与 `PostgresConnection → 简单/扩展命令 → PostgresMessageChannel → PostgresTcpTransport → PostgreSQL`。

- 两个驱动的 `query()` 与 `queryStream()` 都采用有界预算（`maxRows`、`maxChunkRows`、`maxChunkBytes`、`maxResultBytes`、`maxDrainBytes`、`maxDrainTimeMs`），流式模式按 `onResultStart → onRows → onResultEnd` 顺序 `await` 回调。
- 达到行数或字节上限后，MySQL 与 PostgreSQL 简单流式读取会按排空预算继续同步协议；PostgreSQL 参数化流式读取使用未命名 portal 分批拉取，可在截断时提前关闭 portal（仅限制交付行数，不撤销服务端 DML）。无法恢复同步时连接会被停用，不能继续复用。
- 值类型均避免有损转换：MySQL `BIGINT` 与 PostgreSQL `int8` 均映射为 `bigint`，`DECIMAL` / `numeric` 与日期时间保留字符串，二进制 / `bytea` 保留 `Uint8Array`。
- 事务回调返回前必须 `await` 完成所有会话操作；如果回调结束时仍有操作正在进行，驱动会将其视为协议错误，等待该操作结束以完成清理，随后尝试回滚并让 `run()` 抛错。回调结束后，会话对象立即失效。读取事务状态前应先检查 `known` 或 `statusKnown`。

继续阅读 [MySQL 查询与流式读取](Queries.md)、[MySQL 事务](Transactions.md)或 [PostgreSQL 查询、参数与流式读取](PostgreSQL-Queries-and-Streaming.md)、[PostgreSQL 事务、取消与超时](PostgreSQL-Transactions-and-Cancellation.md)。

## 为什么取消需要另一条连接

正在等待服务器结果的会话不能同时复用同一条命令通道发送取消命令，因此两个驱动都使用独立连接：

- **MySQL**：连接级 `features.cancellation.cancel()` 在当前执行处于 `Querying` 时创建独立控制会话，确认原查询已派发且执行序号一致后，发送针对该连接 ID 的 `KILL QUERY`。
- **PostgreSQL**：`cancel()` 使用启动阶段收到的 `backendProcessId` 与 `secretKey`，打开一条独立 TCP（或在启用 TLS 时先协商 `SSLRequest` 的 TLS）连接，直接发送协议级 `CancelRequest` 帧并等待服务端关闭该连接，无需重新做用户认证；中断错误对应非致命的 SQLSTATE `57014`。

两种实现中，控制请求未结束前主连接都会拒绝下一条命令；`Requested` 只表示请求已派发，仍需等待原操作并检查 `ConnectionReuse`。一旦取消已派发但结果无法确认，驱动会关闭并永久停用目标连接，避免延迟到达的控制请求误伤后续查询，且绝不自动重试 SQL。

详见 [MySQL 取消与超时](Cancellation-and-Timeouts.md)和 [PostgreSQL 事务、取消与超时](PostgreSQL-Transactions-and-Cancellation.md)。

## 源码分层不等于安装依赖

源码仓库将公共契约放在 `core`，将两个驱动分别放在 `mysql` 与 `pgsql`。打包构建时，所选驱动会与 `core` 一起编译为一个自包含 HAR（`@arkdb/mysql` 或 `@arkdb/postgres`），应用无需单独安装 `@arkdb/core`。

当同一个应用同时安装 `@arkdb/mysql` 与 `@arkdb/postgres` 时，两个 HAR 各自内置了一份核心代码，因此 `ArkDbError` 等共享构造器的 `instanceof` 身份是包内局部的；多驱动应用应在各自的 Worker 或驱动模块边界内分类与转换错误。

`CoreDbConnection` 等类型用于需要通用连接抽象的集成；MySQL 专用能力通过 `mysqlFeatures` 提供，PostgreSQL 专用能力通过 `postgresFeatures` 提供。应用仍负责凭据、Worker 消息、连接串行使用和关闭。线程边界与双 HAR 共存见 [Worker 集成](Worker-Integration.md)，接口说明见 [MySQL 接口参考](API-Reference.md)与 [PostgreSQL 接口与配置参考](PostgreSQL-API-and-Configuration.md)。
