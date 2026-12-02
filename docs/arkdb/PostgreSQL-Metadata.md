# PostgreSQL 元数据

`@arkdb/postgres` 通过 `connection.features.metadata`（`MetadataProvider`）查询当前已连接 PostgreSQL 数据库的系统目录对象。元查询借用已有连接执行，必须与同一连接上的其他操作串行 `await`。

本页内容：[获取元数据提供者与范围](#获取元数据提供者与范围)、[方法与对象种类](#方法与对象种类)、[元数据查询示例](#元数据查询示例)、[服务器指标说明](#服务器指标说明)。

## 获取元数据提供者与范围

创建 `PostgresConnection` 后即可从 `connection.features.metadata` 获取元数据提供者（无需通过工厂另行构造）。所有查询都在**当前已连接的数据库（catalog）**内运行，并通过 `pg_catalog` 权限函数过滤调用账号可见的对象：

- 跨数据库查询不会自动切换连接。当 `catalog` 参数非空且不等于当前已连接数据库名时，驱动会抛出 `ArkDbErrorKind.Unsupported`，提示重新连接到目标数据库。
- `listSchemas('')` 允许传入空字符串作为 catalog，效果等同于传入当前已连接数据库名。
- 系统自动排除 `pg_toast`、临时 schema（`pg_temp_*`、`pg_toast_temp_*`）、已删除列和内部触发器。
- 元数据标识参数（schema 名、对象名、非空 catalog 名）不得含 NUL 或未配对 UTF-16 代理项，UTF-8 长度上限为 512 字节。

## 方法与对象种类

`supportedObjectKinds` 固定返回 `[DbObjectKind.Table, DbObjectKind.View, DbObjectKind.Routine, DbObjectKind.Trigger]`。传入 `DbObjectKind.Event` 会抛出 `ArkDbErrorKind.Unsupported`（PostgreSQL 不支持调度事件元数据）。

| 方法 | 返回类型 | 说明 |
| --- | --- | --- |
| `listCatalogs()` | `Promise<CatalogInfo[]>` | 列出当前账号具有 `CONNECT` 权限且允许连接的数据库 |
| `listSchemas(catalog: string)` | `Promise<SchemaInfo[]>` | 列出当前数据库内可见的 schema（`system` 标记 `information_schema` 与 `pg_*`）；`catalog` 可为空字符串或当前数据库名 |
| `listObjects(context: DatabaseContext, kind: DbObjectKind)` | `Promise<DbObjectInfo[]>` | 列出指定 schema 下的对象；`subtype` 区分 `TABLE` / `PARTITIONED TABLE`、`VIEW` / `MATERIALIZED VIEW`、`FUNCTION` / `PROCEDURE`（触发器为空字符串） |
| `listColumns(context: DatabaseContext, objectName: string)` | `Promise<ColumnInfo[]>` | 按 `ordinal` 顺序返回表、分区表、视图或物化视图的可见列（含 domain `NOT NULL` 继承判断） |
| `listIndexes(context: DatabaseContext, objectName: string)` | `Promise<IndexInfo[]>` | 返回表、分区表或物化视图上的有效索引及其键列顺序（含表达式键） |
| `listForeignKeys(context: DatabaseContext, objectName: string)` | `Promise<ForeignKeyInfo[]>` | 返回表或分区表上指向可见目标表的外键及其列映射 |

普通查询结果列 `PostgresColumnDef` 不会自动向 `pg_catalog` 补充表名、schema 名或可空性；需要结构信息时请显式调用上述元数据方法。

## 元数据查询示例

将下面的函数保存在 Worker 可调用的模块中，传入已打开且处于 `Ready` 状态的 `PostgresConnection`：

[//]: # (arkdb-example: pg-metadata-inspect)
```typescript
import {
  ArkDbError, DatabaseContext, DbObjectKind, PostgresConnection
} from '@arkdb/postgres';

export async function inspectSchemaTables(
  connection: PostgresConnection,
  schema: string,
  tableName: string
): Promise<string[]> {
  const metadata = connection.features.metadata;
  if (metadata === undefined) {
    throw ArkDbError.unsupported('Metadata provider is unavailable.');
  }
  const output: string[] = [];
  const schemas = await metadata.listSchemas('');
  output.push('Visible schemas: ' + schemas.length.toString());

  const context = new DatabaseContext();
  context.schema = schema;
  const tables = await metadata.listObjects(context, DbObjectKind.Table);
  output.push('Visible tables: ' + tables.length.toString());
  for (const table of tables) {
    output.push(table.name + ' (' + table.subtype + ')');
  }

  const columns = await metadata.listColumns(context, tableName);
  output.push('Visible columns: ' + columns.length.toString());
  for (const column of columns) {
    output.push(column.name + ' | ' + column.nativeTypeName +
      (column.nullable ? ' | NULL' : ' | NOT NULL'));
  }
  return output;
}
```

## 服务器指标说明

`@arkdb/postgres` 1.0.0 **不支持服务器指标**：`connection.features.metrics` 未提供，`PostgresDriverFactory` 也不提供指标创建方法。需要采集 PostgreSQL 服务端统计信息时，请由应用在受控权限下通过常规 SQL 查询显式读取所需视图。
