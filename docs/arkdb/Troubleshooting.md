# 故障排查与问题反馈

排查前请记录驱动包名与 HAR 版本（`@arkdb/mysql` 或 `@arkdb/postgres`）、HarmonyOS API、设备类型以及数据库服务器版本，再按现象检查。

## 安装后找不到 @arkdb/mysql 或 @arkdb/postgres

确认 HAR 已加入真正使用驱动的模块，而不是只放在工程目录。文件依赖路径相对于模块的 `oh-package.json5`，修改后要恢复依赖并重新构建。

只从 `@arkdb/mysql` 或 `@arkdb/postgres` 根入口导入，不要使用包内路径。无需另外安装 `@arkdb/core`。同时安装两个驱动 HAR 时，请按各自包内构造器做 `instanceof` 判断。还要确认应用使用 API 24 兼容工具链。步骤见 [MySQL 加入应用模块](Getting-Started.md#加入应用模块)或 [PostgreSQL 加入应用模块](PostgreSQL-Getting-Started.md#加入应用模块)。

## Worker 无法启动或消息不对

先检查 `build-profile.json5` 注册的入口与创建 Worker 时的路径是否对应。入口不要导出声明，共享 DTO 放在独立模块。

如果是消息转换问题，检查是否发送了连接、`QueryResult`、原始错误或 UI 对象，以及 `bigint` 是否被直接交给 JSON 序列化。同时使用两个驱动时不要跨包判断 `instanceof ArkDbError`，并尽量按驱动隔离 Worker。见 [Worker 集成](Worker-Integration.md)。

## 连不上服务器或认证失败

先用 `validateIssues()`（MySQL）或 `validate()`（PostgreSQL）排除主机、端口、账号和配置错误；再核对最终应用的 INTERNET 权限、目标网络和服务器可达性。

认证错误要检查账号、授权和服务器认证设置。PostgreSQL 驱动支持 `SCRAM-SHA-256`、`MD5` 以及仅在显式启用 `allowCleartextPassword = true` 且激活 `VERIFY_FULL` TLS 时的明文密码认证；其他认证方法会返回 `Unsupported`。不要把原始密码或含用户名、SQL 的服务器消息贴进问题报告，也不要自动重试写入。错误类别见 [MySQL 错误与日志](Errors-and-Logging.md)或 [PostgreSQL 错误类型与日志](PostgreSQL-Types-Errors-and-Compatibility.md#错误类型与日志)。

## 证书校验失败

检查连接时使用的名称是否匹配证书，证书链是否被平台或选定 CA 信任，PEM 文件是否能被 HarmonyOS 应用进程读取。开发电脑上存在该文件，不代表应用沙箱内也能读取。

使用客户端证书时确认公钥证书和私钥成对配置。不要把 `VERIFY_IDENTITY` / `VERIFY_FULL` 改成明文或跳过验证作为自动回退。PostgreSQL 默认 `VERIFY_FULL` 且不静默降级：服务器拒绝 TLS 时报 `SSL_NOT_SUPPORTED` / `SSL_PRE_TLS_ERROR`，主机名不匹配时报 `TLS_HOSTNAME_MISMATCH`。见 [MySQL 连接配置与 TLS](Connections.md)或 [PostgreSQL 连接配置与 TLS](PostgreSQL-Connections.md)。

## 查询结果少了、精度不对或不能转 JSON

先检查 `truncated`、`truncationReason` 和结果预算。`maxRows: 0` 只表示不限行数，其他限制仍然生效。

BIGINT/`int8` 是 `bigint`，DECIMAL/`numeric` 是字符串，SQL NULL 是 `null`，二进制/`bytea` 是 `Uint8Array`。PostgreSQL 中 `float4`/`float8` 的 `NaN` 和 `Infinity` 也会保留为字符串。不要把精确值先转成 `number`，也不要直接序列化整个结果。见 [MySQL 数据类型与结果](Data-Types-and-Results.md)、[MySQL 流式读取](Streaming.md)或 [PostgreSQL 数据类型与结果解码](PostgreSQL-Types-Errors-and-Compatibility.md#数据类型与结果解码)。

## 流式读取时连接关闭

检查结果接收器是否长期不返回，以及是否一直累积行块。等待回调不会暂停网络接收；接收队列和截断后的同步排空都有上限。

记录脱敏后的错误类别与所用预算，先缩小结果或处理每块所需的工作量，不要盲目扩大所有上限。排空失败或同步未知后不能把连接当作已经恢复同步。PostgreSQL 参数化流式读取可能提前关闭 portal，这只限制返回行数而不撤销服务端 DML。见 [MySQL 处理截断](Streaming.md#处理截断)或 [PostgreSQL 有界流式读取与截断](PostgreSQL-Queries-and-Streaming.md#有界流式读取与截断)。

## 设置 statementTimeoutMs 后查询还在执行

- **MySQL**：`QueryOptions.statementTimeoutMs` 只校验数值，不启动语句取消计时器。需要由驱动处理计时、取消宽限和不可复用连接时，使用 `mysqlFeatures.deadlines` 与 `MySqlDeadlineOptions`。见 [MySQL 取消与超时](Cancellation-and-Timeouts.md)。
- **PostgreSQL**：`QueryOptions.statementTimeoutMs` 仅在 `queryStream()` 和 `postgresFeatures.prepared`（含事务回调内带 `QueryOptions` 的步骤）生效，**不适用于简单 `query()`**。见 [PostgreSQL 语句超时与截止时间](PostgreSQL-Transactions-and-Cancellation.md#语句超时与截止时间)。

`Promise.race` 仍只改变调用方等待行为，不能停止服务端执行。

## 预处理、游标、批处理或切换上下文返回 Unsupported

- **MySQL**：先通过 `requireMySqlFeatures(connection)` 获取 MySQL 专用功能，再检查对应成员是否存在。连接必须已经处于 `Ready`，并且没有其他操作正在进行。游标会在两次 `fetch()` 之间继续占用连接；显式预处理语句绑定创建它的连接；会话重置会使旧句柄失效。见[预处理与高级执行](Advanced-Execution.md)。
- **PostgreSQL**：`postgresFeatures.prepared` 提供 `$1..$N` 参数化 `execute()` 与 `queryStream()`，不含命名参数、批处理、`insertRows`、显式游标、`COPY` 或 `resetSession()`；`changeContext()` 仅切换当前数据库内的 schema（`SET search_path`），切换数据库需重新连接；元数据不支持 `DbObjectKind.Event`。见 [PostgreSQL 查询、参数与流式读取](PostgreSQL-Queries-and-Streaming.md)与 [PostgreSQL 连接配置与 TLS](PostgreSQL-Connections.md)。

## 取消返回后能否立即复用连接

不能只看取消请求是否返回。先等待原操作结束，再看取消结果、连接生命周期和会话状态。

MySQL 已发出的 `KILL QUERY` 或 PostgreSQL 已发出的 `CancelRequest` 如果超时或结果未被服务端确认，目标连接都会永久停用。创建新实例，不要重开旧实例。原查询正常完成也可能只是赶在取消之前结束。PostgreSQL 事务中语句出错会进入 `failed_transaction`，需先 `rollback()` 或 `rollbackTo()` 才能继续执行。见 [MySQL 取消结果与连接复用](Cancellation-and-Timeouts.md#取消结果与连接复用)或 [PostgreSQL 事务、取消与超时](PostgreSQL-Transactions-and-Cancellation.md)。

## 服务器指标没有数据

- **MySQL**：检查 `availability` 和错误类别，不把 `data: null` 当成零。核对账号权限、服务器产品和所需的 Performance Schema 数据源，并与同一连接上的其他操作串行执行。见[元数据与服务器指标](Metadata-and-Metrics.md)。
- **PostgreSQL**：`@arkdb/postgres` 1.0.0 不支持服务器指标（不提供 `features.metrics`）。见 [PostgreSQL 元数据](PostgreSQL-Metadata.md#服务器指标说明)。

## 断线或超时后能否重试写入

不要立即重连重试。响应丢失时，写入或提交可能已经发生；关闭连接、取消请求返回，甚至后续回滚成功都不能证明它没发生。

保留原始错误和清理错误，按应用自己的核对流程确认实际结果。若业务需要重试，应先具备相应的结果核对或幂等设计，而不是由驱动盲目重放。见 [MySQL 事务](Transactions.md)或 [PostgreSQL 事务、取消与超时](PostgreSQL-Transactions-and-Cancellation.md)。

## 提交问题时附上什么

驱动问题请提交到 [ArkDB Issues](https://github.com/OrcaSQL-Workbench/ArkDB/issues)，附上：

- 驱动包名（`@arkdb/mysql` 或 `@arkdb/postgres`）、HAR 版本、下载来源，以及是否改过源码。
- DevEco/HarmonyOS API、设备类型，是否在真机上复现。
- 服务器产品和版本，以及连接使用的 TLS 模式。
- 能复现问题的最小步骤、预期与实际结果；SQL 和数据先脱敏。
- `ArkDbError.kind`、可公开的错误码/`nativeCode`/SQLSTATE、脱敏日志；发生在连接、查询、取消还是清理阶段。

文档问题请同时给出页面链接。不要提交密码、私钥、认证材料、客户数据或未经检查的服务器错误原文。
