# PostgreSQL 连接配置与 TLS

`@arkdb/postgres` 使用 PostgreSQL 3.0 协议直连服务器。驱动默认强制 `VERIFY_FULL` 加密并校验证书链与主机名，**不会静默降级**到明文。

本页内容：[连接字段与认证](#连接字段与认证)、[TLS 策略与证书](#tls-策略与证书)、[切换 Schema 与会话生命周期](#切换-schema-与会话生命周期)、[连接与上下文切换示例](#连接与上下文切换示例)。完整字段表见 [PostgreSQL 接口与配置参考](PostgreSQL-API-and-Configuration.md)。

## 连接字段与认证

`PostgresDriverFactory.create(new PostgresConnectionOptions(config, password))` 只创建连接实例，真正的网络握手从 `connect()` 开始。构造连接时会快照配置；密码保存在 `PostgresConnectionOptions` 内部，不放进 `PostgresConnectionConfig`。

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `host` | 空字符串 | 必填；使用 `VERIFY_FULL` 时应与服务器证书匹配 |
| `port` | `5432` | `1..65535` 整数 |
| `user` | 空字符串 | 必填；不得含 NUL 或非法 UTF-16 代理项 |
| `database` | 未设置 | 可选；未设置或为空字符串时默认等于 `user` |
| `applicationName` | `'arkdb'` | 启动参数中的 `application_name` |
| `connectTimeoutMs` | `10000` | 正整数（毫秒），覆盖建连、TLS、认证与启动参数确认的总预算 |
| `allowCleartextPassword` | `false` | 仅在明确设为 `true` 且当前激活 `VERIFY_FULL` TLS 时允许明文密码认证 |

客户端字符集固定以 `client_encoding = UTF8` 启动；如果服务器确认了非 `UTF8` 的客户端编码，连接会以协议错误失败。

驱动支持的认证方式：

- `SCRAM-SHA-256`（推荐）：使用 HarmonyOS 原生 PBKDF2/SHA-256 实现并验证服务端签名；密码不能为空。
- `MD5`：兼容使用 MD5 盐值认证的 PostgreSQL 账号；密码不能为空。
- `cleartext-password`：默认拒绝。只有在 `allowCleartextPassword = true` 且连接已经完成 `PostgresSslMode.VERIFY_FULL` TLS 握手时才允许发送；密码不能为空。

服务器要求其他认证方式（如 Kerberos、GSSAPI、SSPI 等）时，驱动会抛出 `ArkDbErrorKind.Unsupported`。认证类服务器错误（SQLSTATE 以 `28` 开头）映射为 `ArkDbErrorKind.Auth`。

## TLS 策略与证书

`PostgresSslConfig` 位于 `config.ssl`，默认模式是 `PostgresSslMode.VERIFY_FULL`。

| 模式 | 行为 |
| --- | --- |
| `VERIFY_FULL`（默认） | 发送 `SSLRequest` 升级 TLS，同时验证证书链和目标主机名 |
| `VERIFY_CA` | 要求 TLS 并验证证书链，不校验主机名 |
| `REQUIRED` | 要求 TLS 加密，但不验证服务器身份 |
| `DISABLED` | 明文 TCP，不发送 `SSLRequest` |

与 MySQL 的兼容默认值不同，PostgreSQL 驱动没有允许回退到明文的模式。启用非 `DISABLED` 模式时：

- 如果服务器对 `SSLRequest` 回复拒绝（`N`），驱动直接抛出 `ArkDbErrorKind.Tls`（`nativeCode = 'SSL_NOT_SUPPORTED'`），不会静默降级为明文。
- 如果服务器在 TLS 握手前返回错误响应（`E`），驱动抛出 `ArkDbErrorKind.Tls`（`nativeCode = 'SSL_PRE_TLS_ERROR'`）。
- 在 `VERIFY_FULL` 模式下，如果证书主机名（SAN/CN）与 `host` 不匹配，驱动抛出 `ArkDbErrorKind.Tls`，并将 `nativeCode` 设为 `'TLS_HOSTNAME_MISMATCH'`。
- TCP/TLS 传输和证书文件读取失败会保留平台错误码到 `nativeCode`（数值码同时保留在 `code`）。

使用私有 CA 时设置 `config.ssl.caCertPath`；使用双向 TLS 时，`clientCertPath` 与 `clientKeyPath` 必须成对配置，否则 `validate()` 会返回校验错误。`tlsVersions` 仅接受 `'TLSv1.2'` 和 `'TLSv1.3'`。所有证书文件都必须位于 HarmonyOS 应用进程可读路径内。

## 切换 Schema 与会话生命周期

PostgreSQL 的数据库（catalog）和模式（schema）是两层概念，`connection.contextPolicy` 明确声明：

- `catalogsAreSchemas = false`
- `catalogChange = ContextChangeMode.Reconnect`：切换数据库需要关闭或新建连接，以目标 `database` 重新连接。
- `schemaChange = ContextChangeMode.InPlace`：在当前数据库内可通过 `changeContext(context)` 执行 `SET search_path TO <quoted_schema>` 切换默认模式。

调用 `changeContext(context)` 时：

- `context.catalog` 可留空或等于当前已连接数据库名；传入其他数据库名会抛出 `ArkDbErrorKind.Unsupported`，提示需要重新连接。
- `context.schema` 必填且不能为字面量 `"$user"`（防止把 PostgreSQL 的占位词误当作普通 schema 名）；schema 名会通过 `quotePostgresIdentifier()` 加双引号后发送。

生命周期边界：

- 同一 `PostgresConnection` 一次只能执行一个操作，请严格串行 `await`。
- `ping()` 用于健康检查；`close()` 尝试发送 `Terminate` 并清理底层传输。
- `@arkdb/postgres` 1.0.0 不提供 `resetSession()`、连接池、托管 Worker 或自动重连；出现未知协议同步状态时连接会被永久停用，调用方应创建新连接且不要盲目重放写操作。

## 连接与上下文切换示例

将下面的模块保存为 `src\main\ets\sample\PostgresConnectionExample.ets`，由应用的 Worker 传入实际连接参数和密码调用：

[//]: # (arkdb-example: pg-connection-context)
```typescript
import {
  DatabaseContext, PostgresConnection, PostgresConnectionConfig,
  PostgresConnectionOptions, PostgresDriverFactory, PostgresSslMode
} from '@arkdb/postgres';

export class PostgresConnectionFailure extends Error {
  primaryFailure: Object | null;
  cleanupFailure: Object | null;

  constructor(primaryFailure: Object | null, cleanupFailure: Object | null) {
    super('PostgreSQL operation or cleanup failed.');
    this.primaryFailure = primaryFailure;
    this.cleanupFailure = cleanupFailure;
  }
}

export async function connectPingAndSwitchSchema(
  host: string,
  port: number,
  database: string,
  user: string,
  password: string,
  schema: string,
  caCertPath: string
): Promise<string> {
  const config = new PostgresConnectionConfig();
  config.host = host;
  config.port = port;
  config.database = database;
  config.user = user;
  config.ssl.mode = PostgresSslMode.VERIFY_FULL;
  if (caCertPath.length > 0) config.ssl.caCertPath = caCertPath;

  const issues = config.validate();
  if (issues.length > 0) throw issues[0];

  const connection: PostgresConnection = new PostgresDriverFactory().create(
    new PostgresConnectionOptions(config, password)
  );
  let serverVersion = '';
  let primaryFailure: Object | null = null;
  let cleanupFailure: Object | null = null;

  try {
    await connection.connect();
    await connection.ping();
    const context = new DatabaseContext();
    context.schema = schema;
    await connection.changeContext(context);
    serverVersion = connection.serverInfo.version;
  } catch (error) {
    primaryFailure = error as Object;
  }
  try {
    await connection.close();
  } catch (error) {
    cleanupFailure = error as Object;
  }

  if (primaryFailure !== null || cleanupFailure !== null) {
    if (primaryFailure !== null && cleanupFailure === null) throw primaryFailure as Error;
    if (primaryFailure === null && cleanupFailure !== null) throw cleanupFailure as Error;
    throw new PostgresConnectionFailure(primaryFailure, cleanupFailure);
  }
  return serverVersion;
}
```

成功时返回 `connection.serverInfo.version`，并保证连接已经关闭。若需要切换到另一个 PostgreSQL 数据库，请使用新的 `config.database` 创建新连接。
