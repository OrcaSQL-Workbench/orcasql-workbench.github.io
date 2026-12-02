# PostgreSQL 接口与配置参考

本页集中列出 `@arkdb/postgres` 1.0.0 的全部公共导出、配置字段默认值与校验限制。所有类型均从 `@arkdb/postgres` 导入，无需单独依赖 `@arkdb/core`。

本页内容：[工厂与连接](#工厂与连接)、[PostgreSQL 专属能力与辅助函数](#postgresql-专属能力与辅助函数)、[PostgresConnectionConfig](#postgresconnectionconfig)、[PostgresSslConfig](#postgressslconfig)、[QueryOptions 与事务选项](#queryoptions-与事务选项)、[共享核心导出](#共享核心导出)。

## 工厂与连接

使用 `PostgresDriverFactory` 和 `PostgresConnectionOptions` 创建 `PostgresConnection`：

| 工厂成员 | 类型或签名 | 说明 |
| --- | --- | --- |
| `driverId` | `'pgsql'` | 驱动注册标识（可用于 `DbDriverRegistry`） |
| `capabilities` | `PostgresDriverCapabilities` | 声明事务、catalog、schema、预处理、TLS、多结果、流式、取消与元数据能力 |
| `create(options: PostgresConnectionOptions)` | `PostgresConnection` | 创建连接对象，不自动建立网络连接 |

`PostgresConnection` 实现通用 `DbConnection`、`DbStreamingConnection`、`DbConnectionHealth`、`DbContextController`、`DbTransactionController`、`DbExecutionController` 和 `PostgresFeatureConnection`：

| `PostgresConnection` 成员 | 返回或类型 | 说明 |
| --- | --- | --- |
| `connect()`、`ping()`、`close()` | `Promise<void>` | 建连、健康检查与关闭 |
| `query(sql: string)` | `Promise<PostgresQueryResult>` | 简单查询（不支持绑定参数，也不启用 `statementTimeoutMs`） |
| `queryStream(sql, options, sink)` | `Promise<QueryExecutionSummary>` | 简单流式查询 |
| `changeContext(context: DatabaseContext)` | `Promise<void>` | 在当前数据库内执行 `SET search_path` 切换 schema |
| `begin()`、`commit()`、`rollback()` | `Promise<PostgresDatabaseSessionStatus>` | 显式事务控制 |
| `cancel()` | `Promise<QueryCancellationResult>` | 通过独立连接发送 `CancelRequest` |
| `isInterruptionError(error: ArkDbError)` | `boolean` | 判断是否为非致命的 `57014` 取消错误 |
| `state` | `ConnectionState` | `Idle`、`Connecting`、`Authenticating`、`Ready`、`Querying`、`Closed`、`Error` |
| `serverInfo` | `PostgresServerInfo` | 服务器版本、进程号、协议版本、编码、时区与认证方式 |
| `sessionStatus` | `PostgresDatabaseSessionStatus` | `known`、`autocommit`、`inTransaction`、`transactionState` |
| `contextPolicy` | `DatabaseContextPolicy` | `catalogsAreSchemas = false`、`catalogChange = Reconnect`、`schemaChange = InPlace` |
| `features` | `DbConnectionFeatures` | 提供 `streaming`、`health`、`context`、`transactions`、`cancellation`、`metadata`（不提供 `metrics`） |
| `postgresFeatures` | `PostgresConnectionFeatures` | 提供 `prepared` 与 `transactions` |

## PostgreSQL 专属能力与辅助函数

可通过 `connection.postgresFeatures` 或 `requirePostgresFeatures(connection)` 访问 PostgreSQL 专用能力；连接不具备该入口时 `requirePostgresFeatures()` 抛出 `Unsupported`。

| 导出符号 | 用途 |
| --- | --- |
| `PostgresPreparedExecutor` | `execute(sql, parameters, options)` 与 `queryStream(sql, parameters, options, sink)` |
| `PostgresParameter`、`PostgresParameterType`、`PostgresParameterValue` | 17 种强类型参数构造与校验 |
| `PostgresTransactionRunner`、`PostgresSession` | 回调事务执行器及带保存点的作用域会话 |
| `PostgresTransactionOptions`、`PostgresTransactionIsolation` | 事务隔离级别、`readOnly` 与 `deferrable` 选项 |
| `postgresPlaceholders(count, startIndex?)` | 生成 `$1,$2,...`（范围 `$1..$65535`） |
| `quotePostgresIdentifier(parts)` | 双引号转义标识符分段，单段上限 63 UTF-8 字节 |

## PostgresConnectionConfig

密码通过 `new PostgresConnectionOptions(config, password)` 传入，保存在私有 `WeakMap` 中，不暴露在配置对象里。

| 字段 | 类型 | 默认值 | 校验规则 |
| --- | --- | --- | --- |
| `host` | `string` | `''` | 必填（去空白后非空） |
| `port` | `number` | `5432` | `1..65535` 安全整数 |
| `user` | `string` | `''` | 必填；不得含 NUL 或未配对 UTF-16 代理项 |
| `database` | `string`，可选 | 未设置 | 未设置或为空字符串时默认等于 `user`；不得含 NUL 或未配对代理项 |
| `applicationName` | `string` | `'arkdb'` | 不得含 NUL 或未配对 UTF-16 代理项 |
| `ssl` | `PostgresSslConfig` | 新的 `PostgresSslConfig` | 默认 `VERIFY_FULL` |
| `connectTimeoutMs` | `number` | `10000` | 正整数（毫秒） |
| `allowCleartextPassword` | `boolean` | `false` | 为 `true` 时仍须配合激活的 `VERIFY_FULL` TLS |

方法：`validate(): ArkDbError[]`（仅离线校验）、`clone(): PostgresConnectionConfig`（深拷贝 `ssl`）。

## PostgresSslConfig

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `mode` | `PostgresSslMode` | `VERIFY_FULL` | `DISABLED`、`REQUIRED`、`VERIFY_CA`、`VERIFY_FULL`；无静默降级 |
| `caCertPath` | `string`，可选 | 未设置 | 自定义 CA PEM 路径 |
| `clientCertPath` | `string`，可选 | 未设置 | 客户端证书路径，必须与 `clientKeyPath` 成对设置 |
| `clientKeyPath` | `string`，可选 | 未设置 | 客户端私钥路径 |
| `tlsVersions` | `string[]`，可选 | 未设置 | 仅允许 `'TLSv1.2'`、`'TLSv1.3'` |
| `cipherSuites` | `string`，可选 | 未设置 | 显式密码套件 |

`clone()` 返回独立副本。

## QueryOptions 与事务选项

### QueryOptions

| 字段 | 默认值 | 限制与说明 |
| --- | --- | --- |
| `maxRows` | `0` | 非负整数；`0` 表示不限制行数（其他预算仍生效） |
| `maxChunkRows` | `200` | 正整数 |
| `maxChunkBytes` | `262144` | 正整数（字节） |
| `maxResultBytes` | `33554432` | 正整数（字节） |
| `maxResultSets` | `64` | 正整数 |
| `maxDrainBytes` | `33554432` | 正整数（字节） |
| `maxDrainTimeMs` | `5000` | `1..60000`（`MAX_QUERY_DRAIN_TIME_MS`）毫秒 |
| `statementTimeoutMs` | `0` | `0..86400000`（`MAX_STATEMENT_TIMEOUT_MS`）毫秒；大于 `0` 时在 `queryStream()` 和 `postgresFeatures.prepared` 上生效，**不适用于 `query()`** |

### PostgresTransactionOptions

| 字段 | 默认值 | 限制 |
| --- | --- | --- |
| `isolation` | `ReadCommitted` | `ReadCommitted`、`RepeatableRead`、`Serializable` |
| `readOnly` | `false` | 布尔值 |
| `deferrable` | `false` | 仅当 `isolation === Serializable && readOnly === true` 时允许为 `true` |

提供 `validate(): ArkDbError[]` 与 `clone(): PostgresTransactionOptions`。

## 共享核心导出

`@arkdb/postgres` 同时重导出来自 `@arkdb/core` 的通用模型与接口（包含 `CoreDbConnection`、`CoreDbDriverFactory`、`CoreDbExecutionController`、`CoreMetadataProvider`、`CoreSqlValue`、`CoreQueryResultSink`、`CoreDatabaseSessionStatus`、`CoreQueryResultMeta`、`CoreQueryRowChunk`、`CoreQueryResultSummary`、`CoreQueryExecutionSummary`、`CoreDriverCapabilities`），以及错误类型（`ArkDbError`、`ArkDbErrorKind`）、日志类型（`Logger`、`LogLevel`、`LogSink`、`LogTag`、`LOG_DOMAIN`）、估算函数（`estimateSqlValueBytes`、`estimateSqlRowBytes`、`estimateSqlRowsBytes`、`validateQueryOptions`）、注册表（`DbDriverRegistry`）与截止时间基础类（`ConnectionDeadline`、`SystemConnectionTimerPort`、`ConnectionTimerPort`、`connectionCleanupError`、`monotonicNowMs`）。

模型字段与错误细节见 [PostgreSQL 数据类型、错误与兼容性](PostgreSQL-Types-Errors-and-Compatibility.md)。
