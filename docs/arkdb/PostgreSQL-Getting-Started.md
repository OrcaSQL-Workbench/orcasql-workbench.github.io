# PostgreSQL 下载与快速接入

本页介绍如何将 `@arkdb/postgres` 1.0.0 加入已有的 HarmonyOS Stage 项目。目标环境为 HarmonyOS 6.1.1 / API 24，设备类型为 `tablet` 或 `2in1`。

只安装这一个自包含 HAR 即可，不需要克隆 ArkDB、安装它的 npm 依赖、准备 OHPM 发布账号，也无需单独安装 `@arkdb/core`。支持范围与验证清单见 [PostgreSQL 数据类型、错误与兼容性](PostgreSQL-Types-Errors-and-Compatibility.md)。

## 下载同一版本的资产

打开 [PostgreSQL 1.0.0 发布页](https://github.com/OrcaSQL-Workbench/ArkDB/releases/tag/pgsql-v1.0.0)，下载以下三个文件：

| 文件 | 用途 |
| --- | --- |
| [arkdb-postgres-1.0.0.har](https://github.com/OrcaSQL-Workbench/ArkDB/releases/download/pgsql-v1.0.0/arkdb-postgres-1.0.0.har) | 驱动包 |
| [arkdb-postgres-1.0.0.har.sha256](https://github.com/OrcaSQL-Workbench/ArkDB/releases/download/pgsql-v1.0.0/arkdb-postgres-1.0.0.har.sha256) | SHA-256 校验值 |
| [arkdb-postgres-1.0.0.manifest.json](https://github.com/OrcaSQL-Workbench/ArkDB/releases/download/pgsql-v1.0.0/arkdb-postgres-1.0.0.manifest.json) | 包版本、平台与来源信息 |

在下载目录核对摘要：

```powershell
Get-FileHash -Algorithm SHA256 .\arkdb-postgres-1.0.0.har
Get-Content .\arkdb-postgres-1.0.0.har.sha256
```

两个 SHA-256 必须一致。若校验失败，请重新下载并确认 HAR、校验文件和清单来自同一个发布版本。

## 加入应用模块

在使用驱动的应用模块目录（例如 `MyApp\entry`）运行：

```powershell
ohpm install C:\Downloads\arkdb-postgres-1.0.0.har
```

如果希望将包随项目保存，可以放到 `MyApp\libs`，再在 `MyApp\entry\oh-package.json5` 中声明：

```json5
{
  "dependencies": {
    "@arkdb/postgres": "file:../libs/arkdb-postgres-1.0.0.har"
  }
}
```

路径相对于模块的 `oh-package.json5`。恢复依赖后重新构建项目。所有公开类型均从 `@arkdb/postgres` 导入，不要引用包内源文件路径，也无需另行添加 `@arkdb/core`。

确认最终合并的应用权限中包含 `ohos.permission.INTERNET`。证书文件读取、凭据保管和 Worker 生命周期由应用自身负责。

## 首次连接、查询和关闭

把下面的函数放在应用的 Worker 所用模块中，由宿主拥有的 `ThreadWorker` 调用，不要直接放在 ArkUI 事件回调里。`PostgresSslMode.VERIFY_FULL` 为默认 TLS 策略；如果 `database` 留空，将默认连接到与 `user` 同名的数据库。

```typescript
import {
  PostgresConnectionConfig, PostgresConnectionOptions, PostgresDriverFactory,
  PostgresQueryResult, PostgresSslMode
} from '@arkdb/postgres';

export class QueryAndCloseFailure extends Error {
  operationFailure: Object;
  closeFailure: Object;
  constructor(operationFailure: Object, closeFailure: Object) {
    super('Query and connection cleanup both failed.');
    this.operationFailure = operationFailure;
    this.closeFailure = closeFailure;
  }
}

export async function readVersion(host: string, user: string, password: string,
  database: string, caPath: string): Promise<PostgresQueryResult> {
  const config = new PostgresConnectionConfig();
  config.host = host;
  config.user = user;
  config.database = database;
  config.ssl.mode = PostgresSslMode.VERIFY_FULL;
  if (caPath.length > 0) config.ssl.caCertPath = caPath;
  const errors = config.validate();
  if (errors.length > 0) throw errors[0];
  const connection = new PostgresDriverFactory().create(
    new PostgresConnectionOptions(config, password));
  let result: PostgresQueryResult | null = null;
  let operationFailure: Object | null = null;
  let closeFailure: Object | null = null;
  try {
    await connection.connect();
    result = await connection.query('SELECT version()');
  } catch (error) {
    operationFailure = error as Object;
  }
  try { await connection.close(); } catch (error) { closeFailure = error as Object; }
  if (operationFailure !== null && closeFailure !== null) {
    throw new QueryAndCloseFailure(operationFailure, closeFailure);
  }
  if (operationFailure !== null) throw operationFailure as Error;
  if (closeFailure !== null) throw closeFailure as Error;
  if (result === null) throw new Error('Query completed without a result.');
  return result;
}
```

示例使用 `QueryAndCloseFailure` 同时保留查询失败与关闭失败，避免 `close()` 抛错覆盖原始异常。密码通过 `PostgresConnectionOptions` 单独传入，不写入 `PostgresConnectionConfig` 或日志；连接创建时会快照配置，之后修改外部 `config` 不会影响已创建的连接。

需要传入外部参数值时，不要拼接 SQL 文本，改用[参数化查询与流式读取](PostgreSQL-Queries-and-Streaming.md)。标识符组件使用 `quotePostgresIdentifier()` 转义。

## 接入 Worker 与下一步

- **独立 Worker 示例**：参考 [PostgreSQL Stage 示例](https://github.com/OrcaSQL-Workbench/ArkDB/tree/pgsql-v1.0.0/examples/postgres-client)，并在 [Worker 集成](Worker-Integration.md)查看线程边界、DTO 设计和与 `@arkdb/mysql` 同时集成时的双 HAR 共存规则。
- **TLS、认证与上下文切换**：阅读 [PostgreSQL 连接配置与 TLS](PostgreSQL-Connections.md)。
- **参数绑定与流式读取**：阅读 [PostgreSQL 查询、参数与流式读取](PostgreSQL-Queries-and-Streaming.md)。
- **事务、取消与语句超时**：阅读 [PostgreSQL 事务、取消与超时](PostgreSQL-Transactions-and-Cancellation.md)。
- **元数据查询**：阅读 [PostgreSQL 元数据](PostgreSQL-Metadata.md)。
