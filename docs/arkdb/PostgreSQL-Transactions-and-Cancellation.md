# PostgreSQL 事务、取消与超时

本页说明如何在 `@arkdb/postgres` 中管理回调事务与保存点、通过独立取消连接发送 `CancelRequest`，以及正确区分连接超时与语句超时。

本页内容：[回调事务与保存点](#回调事务与保存点)、[显式事务控制与失败事务状态](#显式事务控制与失败事务状态)、[取消正在执行的查询](#取消正在执行的查询)、[语句超时与截止时间](#语句超时与截止时间)、[取消与超时示例](#取消与超时示例)。

## 回调事务与保存点

推荐使用 `connection.postgresFeatures.transactions`（或 `requirePostgresFeatures(connection).transactions`）提供的 `run(options, body)`。回调成功返回时自动提交，抛错时自动回滚；连接本身的打开与关闭仍由调用方负责。

```typescript
import {
  ArkDbError, PostgresConnection, PostgresSession, PostgresTransactionOptions
} from '@arkdb/postgres';

export async function runReadOnly(connection: PostgresConnection): Promise<void> {
  const transactions = connection.postgresFeatures.transactions;
  if (transactions === undefined) throw ArkDbError.unsupported('Transactions unavailable.');
  const options = new PostgresTransactionOptions();
  options.readOnly = true;
  await transactions.run<void>(options, async (session: PostgresSession): Promise<void> => {
    await session.query('SELECT 1');
  });
}
```

`PostgresTransactionOptions` 字段与规则：

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `isolation` | `PostgresTransactionIsolation.ReadCommitted` | 可选 `ReadCommitted`、`RepeatableRead`、`Serializable` |
| `readOnly` | `false` | `true` 时以 `READ ONLY` 开启事务 |
| `deferrable` | `false` | 仅当 `isolation === Serializable` 且 `readOnly === true` 时允许设为 `true`，否则 `validate()` / `run()` 返回 `Validation` 错误 |

`PostgresSession` 在回调内提供：

- `query(sql)`、`queryStream(sql, options, sink)` 以及 `session.postgresFeatures.prepared`（参数化 `execute` / `queryStream`）。
- `savepoint(name)`、`rollbackTo(name)`、`releaseSavepoint(name)`（名称经 `quotePostgresIdentifier()` 转义，须满足非空及 63 字节上限）。
- 只读的 `serverInfo` 与 `sessionStatus`。

会话生命周期边界：

- 回调内必须串行 `await` 所有会话操作，不得在回调返回后继续保留或调用 `session`。
- 如果回调返回或抛错时仍有未结束的会话命令，驱动会将其视为协议错误，等待该操作结算后尝试回滚，并让 `run()` 抛错。

## 显式事务控制与失败事务状态

除回调 runner 外，`PostgresConnection` 直接提供低层方法 `begin()`、`commit()`、`rollback()`，返回 `Promise<PostgresDatabaseSessionStatus>`。若通过通用接口 `connection.features.transactions` 调用，其静态返回类型为 `DatabaseSessionStatus`（`sessionStatus` 同样声明为 `DatabaseSessionStatus`），在严格 ArkTS 下读取 `transactionState` 前应先用 `instanceof PostgresDatabaseSessionStatus` 收窄类型。

读取事务状态前先检查 `sessionStatus.known`。`PostgresDatabaseSessionStatus.transactionState`（`PostgresTransactionState`）直接映射 PostgreSQL `ReadyForQuery` 状态字节：

| 状态值 | 含义 |
| --- | --- |
| `idle` | 不在事务块中 |
| `in_transaction` | 正在正常事务块中 |
| `failed_transaction` | 事务块内某条语句出错，已进入失败事务态 |

在 PostgreSQL 中，一旦事务进入 `failed_transaction`，后续普通语句都会被服务器拒绝，直到执行 `rollback()` 或 `rollbackTo(savepoint)` 回到出错前的保存点。

## 取消正在执行的查询

调用 `connection.cancel()` 或 `connection.features.cancellation.cancel()` 时，驱动不会向正在等待结果的连接塞入命令，而是按当前连接配置打开一条**独立**的 TCP（或当 `ssl.mode !== DISABLED` 时先执行 `SSLRequest` 升级的 TLS）连接，发送 PostgreSQL 协议的 `CancelRequest`（携带启动时收到的 `backendProcessId` 与 `secretKey`），并等待服务端关闭该取消连接。

- 返回 `QueryCancellationResult`，包含 `outcome`（`Requested` 或 `NotRunning`）与 `connectionReuse`。
- `Requested` 只代表取消请求已派发，不能证明服务端实际中断了原查询；请始终等待原操作结束并检查结果与连接状态。
- 使用 `connection.isInterruptionError(error)`（或 `controller.isInterruptionError(error)`）判断原查询是否被服务端中断。该方法仅在错误为 `ArkDbErrorKind.Server`、`sqlState === '57014'`、严重度不是 `FATAL`/`PANIC` 且不含组合清理错误时返回 `true`。
- 若 `CancelRequest` 已写出但服务端关闭未被确认，驱动会停用主连接，避免后续查询复用状态不明的连接。

## 语句超时与截止时间

| 设置 | 生效范围与行为 |
| --- | --- |
| `PostgresConnectionConfig.connectTimeoutMs` | 覆盖 `connect()`（TCP、TLS、认证与启动参数）以及取消连接的建连/派发预算；默认 `10000` 毫秒 |
| `QueryOptions.statementTimeoutMs` | 仅在设为正整数（最大 `86400000` 毫秒）时，对 `queryStream()` 和 `postgresFeatures.prepared`（`execute` / `queryStream`，含事务回调内带 `QueryOptions` 的步骤）启用驱动侧截止时间计时器；**不适用于 `query()`** |

当 `statementTimeoutMs` 到期时：

1. 驱动锁定 `ArkDbErrorKind.Timeout` 错误并停止向消费者交付结果。
2. 若命令已发送到网络，驱动自动通过独立连接触发 `CancelRequest`，并在 `maxDrainTimeMs` 宽限期内等待原命令与服务端恢复同步。
3. 若宽限期内未能恢复同步，或取消未收敛，驱动会停用连接并在错误中附带清理失败信息。

超时、取消返回或连接断线本身都不能证明写操作未在服务端提交；不要对不确定结果的写入盲目重试。

## 取消与超时示例

下面演示在 Worker 中取消一条耗时只读查询，以及通过 `statementTimeoutMs` 限制参数化查询的执行时长：

[//]: # (arkdb-example: pg-cancel-timeout)
```typescript
import {
  ArkDbError, ConnectionState, PostgresConnection, PostgresParameter,
  PostgresParameterType, QueryOptions, requirePostgresFeatures
} from '@arkdb/postgres';

export class PostgresCancellationFailure extends Error {
  queryFailure: Object | null;
  cancelFailure: Object | null;

  constructor(queryFailure: Object | null, cancelFailure: Object | null) {
    super('PostgreSQL query or cancellation failed; check the execution outcome.');
    this.queryFailure = queryFailure;
    this.cancelFailure = cancelFailure;
  }
}

export class PostgresQueryObservation {
  failure: Object | null = null;
}

export async function cancelSleepQuery(connection: PostgresConnection): Promise<string> {
  if (connection.state !== ConnectionState.Ready) {
    throw ArkDbError.validation('Connection must be ready before querying.');
  }
  const controller = connection.features.cancellation;
  if (controller === undefined) {
    throw ArkDbError.unsupported('Cancellation is unavailable.');
  }
  const query = new PostgresQueryObservation();
  const running = connection.query('SELECT pg_sleep(10)').then(
    (): void => {},
    (error: Object): void => { query.failure = error; }
  );
  let cancelFailure: Object | null = null;
  try {
    await controller.cancel();
  } catch (error) {
    cancelFailure = error as Object;
  }
  await running;
  const queryFailure = query.failure;
  const interrupted = queryFailure instanceof ArkDbError &&
    controller.isInterruptionError(queryFailure);
  if (cancelFailure !== null || (queryFailure !== null && !interrupted)) {
    throw new PostgresCancellationFailure(queryFailure, cancelFailure);
  }
  return interrupted ? 'interrupted' : 'completed before cancellation took effect';
}

export async function queryWithStatementTimeout(
  connection: PostgresConnection,
  timeoutMs: number
): Promise<string> {
  const prepared = requirePostgresFeatures(connection).prepared;
  if (prepared === undefined) {
    throw ArkDbError.unsupported('Prepared execution is unavailable.');
  }
  const options = new QueryOptions();
  options.statementTimeoutMs = timeoutMs;
  const result = await prepared.execute(
    'SELECT $1::text AS probe',
    [new PostgresParameter(PostgresParameterType.Text, 'ok')],
    options
  );
  return String(result.rows[0][0]);
}
```
