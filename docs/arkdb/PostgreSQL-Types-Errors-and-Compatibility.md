# PostgreSQL 数据类型、错误与兼容性

本页说明 `@arkdb/postgres` 1.0.0 的结果解码映射、原生结果模型、错误字段与日志脱敏、双 HAR 构造器边界以及平台与验证范围。

本页内容：[数据类型与结果解码](#数据类型与结果解码)、[结果与服务器信息模型](#结果与服务器信息模型)、[错误类型与日志](#错误类型与日志)、[兼容性与验证范围](#兼容性与验证范围)。

## 数据类型与结果解码

`@arkdb/postgres` 的 `SqlValue` 为 `string | number | bigint | boolean | Uint8Array | null`。结果始终以文本格式（格式码 `0`）按列 `typeOid` 严格解码（UTF-8 校验不允许内嵌 NUL）：

| PostgreSQL 类型（OID） | `DbValueKind` | ArkTS 值类型 | 说明 |
| --- | --- | --- | --- |
| SQL `NULL` | 取决于列类型 | `null` | 不是字符串 `"NULL"` |
| `bool`（16） | `Boolean` | `boolean` | 解码 `'t'` / `'f'` |
| `int2`（21）、`int4`（23）、`oid`（26） | `Integer` | `number` | 严格整数范围校验 |
| `int8`（20） | `BigInteger` | `bigint` | 保留 64 位整数精度，不要转成 `number` |
| `float4`（700）、`float8`（701） | `FloatingPoint` | `number` 或 `string` | 有限值按 IEEE-754 精确转换；`NaN`、`Infinity`、`'-Infinity'` 保留原始字符串 |
| `numeric`（1700） | `Decimal` | `string` | 保留精确十进制或特殊值文本 |
| `bytea`（17） | `Binary` | `Uint8Array` | 支持十六进制（`\x...`）与转义格式解码 |
| `date`（1082）、`time`（1083）、`timetz`（1266）、`timestamp`（1114）、`timestamptz`（1184）、`interval`（1186） | `Date` / `Time` / `DateTime` / `Text` | `string` | 原样保留服务端文本，不做隐式时区换算 |
| `uuid`（2950） | `Uuid` | `string` | 校验标准小写 36 字符 UUID |
| `json`（114）、`jsonb`（3802） | `Json` | `string` | 保留原始 JSON 文本 |
| `text`、`varchar`、`bpchar`、`char`、`name`、`xml`、`money`、`bit`、`varbit` | `Text` | `string` | 严格 UTF-8 文本 |
| 内置数组类型（如 `_int4`、`_text`、`_uuid`、`_jsonb` 等） | `Array` | `string` | 保留 PostgreSQL 数组文本表示 |
| 其他自定义或未收录 OID | `Unknown` | `string` | 保留文本，不丢失数据 |

`JSON.stringify` 不能直接序列化 `bigint`；向 UI 发送 Worker DTO 时应显式转换精确值和二进制数据。

## 结果与服务器信息模型

- **`PostgresColumnDef`**（继承 `ColumnDef`）：额外包含 `tableOid`、`columnAttributeNumber`、`typeOid`、`typeSize`、`typeModifier`、`formatCode`。查询返回的列描述不会自动反查系统目录，因此 `sourceSchema` 和 `sourceTable` 为空字符串，`nullable` 固定为 `true`；需要真实约束时请使用 [PostgreSQL 元数据](PostgreSQL-Metadata.md)。
- **`PostgresQueryResult`**（继承 `QueryResult`）：包含 `columns: PostgresColumnDef[]`、`additionalResults: PostgresQueryResult[]`、`commandTag`、`affectedRowsExact?: bigint`、`rowCountExact?: bigint`，以及继承的 `rows`、`affectedRows`、`loadedBytes`、`executionTimeMs`、`truncated`、`truncationReason`、`statusKnown`、`autocommit`、`inTransaction`。
- **`PostgresQueryResultSummary`**（继承 `QueryResultSummary`）：包含 `commandTag`、`affectedRowsKnown`、`affectedRowsExact?: bigint`、`rowCountExact?: bigint`。
- **`PostgresServerInfo`**（继承 `ServerInfo`）：包含 `backendProcessId`、`protocolMajor`（`3`）、`protocolMinor`（`0`）、`serverEncoding`、`integerDatetimes`、`dateStyle`、`timeZone`、`authPlugin`（`PostgresAuthMethod`：`''` / `'scram-sha-256'` / `'md5'` / `'cleartext-password'`）。
- **`PostgresDatabaseSessionStatus`**（继承 `DatabaseSessionStatus`）：新增 `transactionState: PostgresTransactionState`（`'idle'` / `'in_transaction'` / `'failed_transaction'`）。

## 错误类型与日志

驱动错误基于 `ArkDbError`（类别由 `ArkDbErrorKind` 表达：`Network`、`Tls`、`Auth`、`Protocol`、`Server`、`Timeout`、`Cancelled`、`Validation`、`Unsupported`）。

来自 PostgreSQL 服务器的 `ErrorResponse` 会构造成 **`PostgresError`**（继承 `ArkDbError`）：

- SQLSTATE 以 `28` 开头时 `kind` 为 `ArkDbErrorKind.Auth`，其余为 `ArkDbErrorKind.Server`；`sqlState` 和 `nativeCode` 均记录该 SQLSTATE。
- 诊断字段包含 `severity`、`localizedSeverity`、`detail`、`hint`、`position`、`internalPosition`、`internalQuery`、`where`、`schemaName`、`tableName`、`columnName`、`dataTypeName`、`constraintName`、`sourceFile`、`sourceLine`、`sourceRoutine`。
- 传输层与证书错误：TCP/TLS 和证书文件读取错误保留平台错误码到 `nativeCode`（数值码同时写入 `code`）；主机名校验失败时 `nativeCode` 为 `'TLS_HOSTNAME_MISMATCH'`；`SSLRequest` 被拒时 `nativeCode` 为 `'SSL_NOT_SUPPORTED'` 或 `'SSL_PRE_TLS_ERROR'`。

**双 HAR 共存时的构造器边界**：每个驱动 HAR 各自内置了一份 `@arkdb/core` 代码，因此 `ArkDbError`、`PostgresError` 等构造器身份都是**包内局部**的。同时安装 `@arkdb/mysql` 和 `@arkdb/postgres` 时，不要用 `@arkdb/mysql` 导入的 `ArkDbError` 对 `@arkdb/postgres` 抛出的错误做 `instanceof` 判断；请在各自驱动的 Worker 或处理模块内使用对应包导出的类型。

驱动日志通过 `Logger`、`LogLevel`、`LogSink`、`LogTag` 与 `LOG_DOMAIN` 控制（例如在 Worker 内调用 `Logger.setLevel(LogLevel.OFF)` 关闭驱动日志）。不要把密码、私钥、`PostgresError.message`/`detail`/`internalQuery` 原文直接输出到外部日志或跨线程展示。

[//]: # (arkdb-example: pg-error-handling)
```typescript
import { ArkDbError, ArkDbErrorKind, PostgresError } from '@arkdb/postgres';

export function formatPostgresPublicError(error: Object): string {
  if (!(error instanceof ArkDbError)) {
    return 'Unexpected PostgreSQL failure; no operation was replayed.';
  }
  let text = 'PostgreSQL error: ' + error.kind;
  if (error.nativeCode !== undefined) text += ', nativeCode=' + String(error.nativeCode);
  if (error.sqlState !== undefined) text += ', SQLSTATE=' + error.sqlState;
  if (error instanceof PostgresError && error.severity.length > 0) {
    text += ', severity=' + error.severity;
  }
  if (error.kind === ArkDbErrorKind.Tls) {
    text += '. Check certificate chain, hostname, and TLS mode.';
  } else if (error.kind === ArkDbErrorKind.Auth) {
    text += '. Check account credentials and server authentication policy.';
  }
  return text;
}
```

## 兼容性与验证范围

| 项目 | 要求 |
| --- | --- |
| 当前版本 | [1.0.0](https://github.com/OrcaSQL-Workbench/ArkDB/releases/tag/pgsql-v1.0.0) |
| HarmonyOS | 6.1.1 / API 24 |
| 设备类型 | `tablet`、`2in1` |
| 包格式 | 使用规范化 OHM URL 的自包含字节码 HAR（内置 core 1.1.0） |
| 安装方式 | 在应用模块中使用本地 HAR 依赖 |

**当前支持**：PostgreSQL 3.0 协议启动、TCP/TLS（默认 `VERIFY_FULL`）、`SCRAM-SHA-256` / `MD5` / 显式启用且在 `VERIFY_FULL` 下的明文密码认证、简单查询、`$1..$N` 类型化参数执行、有界简单/portal 流式读取、回调与显式事务/保存点、`SET search_path` schema 切换、`CancelRequest` 取消、语句超时（流式与预处理）、目录元数据。

**当前不支持**：服务器指标（`features.metrics`）、连接池、自动管理 Worker、自动重连、`resetSession()`、命名参数、批处理/`insertRows`、显式服务端游标句柄、客户端语句缓存、`COPY`、二进制结果集解码、`LISTEN`/`NOTIFY` 异步推送接口。

版本变更见 [PostgreSQL CHANGELOG](https://github.com/OrcaSQL-Workbench/ArkDB/blob/pgsql-v1.0.0/pgsql/CHANGELOG.md)。上线实际业务前，请在目标设备、目标 PostgreSQL 版本和真实网络环境中验证：

- `VERIFY_FULL` 证书链与主机名校验（含私有 CA 或客户端证书场景）；
- 实际账号认证方式（`SCRAM-SHA-256` / `MD5`）及错误提示；
- 业务涉及的 OID 类型、大结果集流式截断与 portal 提前关闭行为；
- 事务提交、回滚、保存点与 `failed_transaction` 恢复流程；
- 独立连接 `CancelRequest` 取消、`statementTimeoutMs` 超时收敛与连接清理；
- Worker 生命周期及与 `@arkdb/mysql` 共存时的隔离性。
