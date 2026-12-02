# PostgreSQL 查询、参数与流式读取

`@arkdb/postgres` 区分简单查询（`query()` / `queryStream()`）和扩展协议参数化查询（`postgresFeatures.prepared`）。本页说明如何安全绑定参数、引用标识符、逐块流式读取以及处理截断边界。

本页内容：[简单查询](#简单查询)、[参数化查询与标识符转义](#参数化查询与标识符转义)、[参数类型与校验](#参数类型与校验)、[有界流式读取与截断](#有界流式读取与截断)、[当前不支持的执行特性](#当前不支持的执行特性)。

## 简单查询

`connection.query(sql)` 使用 PostgreSQL Simple Query 协议，只接受 SQL 文本，不接受绑定参数。不要把不可信用户输入拼接到 `query()` 中。

返回对象是 `PostgresQueryResult`：

- `columns`（`PostgresColumnDef[]`）和 `rows`（`SqlValue[][]`）保存第一个结果集。
- 若简单查询文本中包含多条语句并返回多个结果集，后续结果集位于 `result.additionalResults`。
- `commandTag` 保存服务端命令标签（例如 `SELECT 2`、`INSERT 0 1`）；`affectedRows`、`affectedRowsExact`（`bigint`）和 `rowCountExact`（`bigint`）记录受影响或返回的行数。
- 简单缓冲查询 `connection.query()` 超过默认的 `maxResultBytes`（32 MiB）或 `maxResultSets`（64）上限时，不会返回截断结果，而是抛出 `ArkDbErrorKind.Protocol` 并停用连接；返回后应检查 `result.statusKnown`。需要自定义有界截断时，请使用 `prepared.execute()` 或流式读取。

`COPY TO STDOUT`、`COPY FROM STDIN` 和 `COPY BOTH` 均不支持，会抛出 `ArkDbErrorKind.Unsupported`：在简单查询中，`COPY TO STDOUT` 会排空到就绪状态，`COPY FROM STDIN` 会发送 `CopyFail` 并排空后恢复就绪（排空失败则停用），`COPY BOTH` 会立即停用连接；在扩展/参数化查询（`prepared.execute()`、`prepared.queryStream()`）中，`COPY FROM STDIN` 与 `COPY BOTH` 都会立即停用连接，避免协议流失步。

## 参数化查询与标识符转义

带有外部值的查询应通过 `connection.postgresFeatures.prepared`（或 `requirePostgresFeatures(connection).prepared`）执行：

- `prepared.execute(sql, parameters, options)`：使用未命名扩展协议（`Parse` / `Bind` / `Describe` / `Execute` / `Sync`）返回有界的 `PostgresQueryResult`；超过 `maxRows` 或 `maxResultBytes` 时会排空剩余消息并返回 `result.truncated === true` 与 `result.truncationReason`（`'rowLimit'` / `'resultBytes'`），读取前请先检查 `result.truncated` 与 `result.statusKnown`。
- `prepared.queryStream(sql, parameters, options, sink)`：通过未命名 portal 按块抓取结果，返回 `QueryExecutionSummary`。

占位符使用 PostgreSQL 原生位置语法 `$1`、`$2`、…，最多支持 `65535` 个参数。可使用辅助函数：

- `postgresPlaceholders(count, startIndex?)`：生成 `$1,$2,...`（范围需在 `$1..$65535` 内）。
- `quotePostgresIdentifier(parts)`：对标识符分段加双引号（内部 `"` 转义为 `""`）并以 `.` 连接，用于表名、schema 名或列名。每段不能为空、不得含 NUL 或非法 UTF-16 代理项，且 UTF-8 长度不得超过 PostgreSQL 的 63 字节 `NAMEDATALEN` 上限。

[//]: # (arkdb-example: pg-prepared-execute)
```typescript
import {
  ArkDbError, PostgresConnection, PostgresParameter, PostgresParameterType,
  PostgresQueryResult, QueryOptions, postgresPlaceholders, quotePostgresIdentifier,
  requirePostgresFeatures
} from '@arkdb/postgres';

export async function findUsersByIds(
  connection: PostgresConnection,
  schema: string,
  table: string,
  ids: number[]
): Promise<PostgresQueryResult> {
  const prepared = requirePostgresFeatures(connection).prepared;
  if (prepared === undefined) {
    throw ArkDbError.unsupported('Prepared execution is unavailable.');
  }
  const sql =
    'SELECT id, name FROM ' +
    quotePostgresIdentifier([schema, table]) +
    ' WHERE id IN (' + postgresPlaceholders(ids.length) + ') ORDER BY id';
  const parameters: PostgresParameter[] = ids.map(
    (id: number): PostgresParameter => new PostgresParameter(PostgresParameterType.Int4, id)
  );
  const options = new QueryOptions();
  options.maxRows = 500;
  options.statementTimeoutMs = 15000;
  return await prepared.execute(sql, parameters, options);
}
```

## 参数类型与校验

构造 `new PostgresParameter(type, value)` 时会立即校验值类型与合法性；所有类型均接受 `null` 作为 SQL `NULL`。除 `Bytea` 以二进制格式发送外，其余参数以 UTF-8 文本格式编码发送，并受单条消息最大 `32 MiB` 限制。

| `PostgresParameterType` | 允许的非空值类型 | 校验规则 |
| --- | --- | --- |
| `Unspecified`、`Text` | `string` | 不得含 NUL 或未配对 UTF-16 代理项 |
| `Boolean` | `boolean` | 编码为 `'true'` / `'false'` |
| `Int2` | `number` | `-32768..32767` 的安全整数 |
| `Int4` | `number` | `-2147483648..2147483647` 的安全整数 |
| `Int8` | `bigint` | `-9223372036854775808n..9223372036854775807n` |
| `Numeric` | `string` | 非空、合法文本（保留十进制精度） |
| `Float4` | `number` | 有限值不得在 `Math.fround()` 下溢出 |
| `Float8` | `number` | IEEE-754 浮点数 |
| `Bytea` | `Uint8Array` | 构造时深拷贝，以二进制格式发送 |
| `Uuid` | `string` | 36 字符标准 UUID（`xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`） |
| `Json`、`Jsonb` | `string` | 非空且能通过 `JSON.parse()` 校验 |
| `Date`、`Time`、`Timestamp`、`TimestampTz` | `string` | 非空、合法文本 |

结果列始终请求文本格式（格式码 `0`）并按 OID 解码；若服务端返回非文本格式码，驱动会抛出 `ArkDbErrorKind.Unsupported`。完整解码映射见 [PostgreSQL 数据类型、错误与兼容性](PostgreSQL-Types-Errors-and-Compatibility.md)。

## 有界流式读取与截断

处理大结果集时，使用 `connection.queryStream(sql, options, sink)` 或 `prepared.queryStream(sql, parameters, options, sink)`，通过 `QueryOptions` 限制 `maxRows`、`maxChunkRows`、`maxChunkBytes` 和 `maxResultBytes`。

```typescript
import {
  ArkDbError, PostgresConnection, PostgresParameter, PostgresParameterType,
  QueryExecutionSummary, QueryOptions, QueryResultSink
} from '@arkdb/postgres';

export async function streamById(connection: PostgresConnection, id: number,
  sink: QueryResultSink): Promise<QueryExecutionSummary> {
  const prepared = connection.postgresFeatures.prepared;
  if (prepared === undefined) throw ArkDbError.unsupported('Prepared execution unavailable.');
  const options = new QueryOptions();
  options.maxRows = 100;
  options.maxChunkRows = 20;
  options.maxChunkBytes = 64 * 1024;
  options.maxResultBytes = 1024 * 1024;
  options.statementTimeoutMs = 15000;
  return prepared.queryStream('SELECT $1::int4 AS id',
    [new PostgresParameter(PostgresParameterType.Int4, id)], options, sink);
}
```

流式读取时的关键行为：

- 驱动按 `onResultStart → onRows → onResultEnd` 顺序依次 `await` 你的 `QueryResultSink` 回调；不要在回调中无限累积所有行块。
- **简单流式查询（`connection.queryStream`）**：触发截断后，驱动会在 `maxDrainBytes` 与 `maxDrainTimeMs` 预算内排空剩余服务端消息以恢复协议同步。
- **参数化流式查询（`prepared.queryStream`）**：按批次从未命名 portal 拉取行；达到上限时可能**提前关闭** portal 并结束接收。注意：提前关闭 portal 只限制交付给应用的行数，**不会限制服务端 DML**（例如带 `RETURNING` 的 `INSERT`/`UPDATE`/`DELETE`）已经产生或继续产生的数据变更。
- 始终检查返回的 `QueryExecutionSummary`（含 `truncated` 与 `statusKnown`），不要假定全部行都已交付。若同步状态未知，驱动会停用该连接，避免脏状态被后续查询复用。

## 当前不支持的执行特性

`@arkdb/postgres` 1.0.0 专注于简单查询、扩展协议参数化执行与 portal 流式读取，**不包含**以下接口：

- 命名参数语法（如 `:name`，请使用 `$1..$N`）
- 批处理 API 或受限多行 `insertRows` 辅助器
- 客户端预处理语句缓存或显式可重用语句句柄
- 显式服务端游标对象接口
- 二进制结果集解码与 `COPY` 数据流
