import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET


sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from build_docs import ARKDB_VIEWER_ROUTE, MANUALS, Documentation, build_site, export_wiki
from validate_site import Page


FIXTURES = Path(__file__).parent / "fixtures"

AUTHORED_EXAMPLES = {
    "connection-config": "Connections.md",
    "connection-lifecycle": "Connections.md",
    "connection-call": "Connections.md",
    "crud-create": "Queries.md",
    "crud-insert": "Queries.md",
    "crud-read": "Queries.md",
    "crud-update": "Queries.md",
    "crud-delete": "Queries.md",
    "crud-call": "Queries.md",
    "streaming-call": "Streaming.md",
    "transaction-call": "Transactions.md",
    "cancellation-call": "Cancellation-and-Timeouts.md",
    "metadata-columns": "Metadata-and-Metrics.md",
    "metrics-availability": "Metadata-and-Metrics.md",
    "values-read": "Data-Types-and-Results.md",
    "error-cleanup": "Errors-and-Logging.md",
    "logging-level": "Errors-and-Logging.md",
    "worker-messages": "Worker-Integration.md",
    "worker-host": "Worker-Integration.md",
    "worker-entry": "Worker-Integration.md",
    "pg-connection-context": "PostgreSQL-Connections.md",
    "pg-prepared-execute": "PostgreSQL-Queries-and-Streaming.md",
    "pg-cancel-timeout": "PostgreSQL-Transactions-and-Cancellation.md",
    "pg-metadata-inspect": "PostgreSQL-Metadata.md",
    "pg-error-handling": "PostgreSQL-Types-Errors-and-Compatibility.md",
}

RELEASE_GUIDE_FIXTURES = (
    ("mysql", "arkdb-mysql-1.1.0-examples.json"),
    ("pgsql", "arkdb-postgres-1.0.0-examples.json"),
)


class ArkDbManualTests(unittest.TestCase):
    def setUp(self):
        self.manual = MANUALS["arkdb"]
        self.documentation = Documentation(self.manual.source, self.manual)

    def test_examples_match_the_downloaded_release_guide(self):
        examples = {}
        for driver, filename in RELEASE_GUIDE_FIXTURES:
            baseline = json.loads((FIXTURES / filename).read_text(encoding="utf-8"))
            for name, source in baseline["examples"].items():
                examples[f"{driver}:{name}"] = source
        found = set()
        authored = {}
        for page in self.documentation.pages:
            _, tokens, _ = self.documentation.parsed(page)
            lines = page.content.splitlines()
            for token in tokens:
                if token.type != "fence" or token.info != "typescript":
                    continue
                previous = lines[token.map[0] - 1] if token.map[0] else ""
                marker = re.fullmatch(r"\[//\]: # \(arkdb-example: ([a-z-]+)\)", previous)
                if marker:
                    identifier = marker[1]
                    self.assertIn(identifier, AUTHORED_EXAMPLES, f"Unknown manual example: {identifier}")
                    self.assertNotIn(identifier, authored, f"Duplicate manual example: {identifier}")
                    self.assertEqual(page.source, AUTHORED_EXAMPLES[identifier])
                    authored[identifier] = token.content
                else:
                    names = [name for name, source in examples.items() if source == token.content]
                    self.assertTrue(names, f"{page.source}: unmarked ArkTS example differs from the released guide")
                    found.update(names)
        self.assertEqual(found, set(examples), "A released usage example is missing from the manual")
        self.assertEqual(set(authored), set(AUTHORED_EXAMPLES), "A topic-specific example is missing")

    def test_public_manual_avoids_maintainer_only_release_language(self):
        forbidden_phrases = (
            "工程预览",
            "当前没有 PostgreSQL",
            "旧版 tag",
            "不把开发分支中的版本号当作已经发布",
            "旧书签",
            "源码提交",
            "密封发行记录",
            "发布证据",
        )
        unsupported_databases = ("SQLite", "Oracle", "SQL Server")
        raw_revision = re.compile(r"(?<![0-9a-f])(?:[0-9a-f]{40}|[0-9a-f]{64})(?![0-9a-f])")
        project = self.documentation.source.parent.parent
        public_surfaces = [
            *sorted(self.documentation.source.glob("*.md")),
            project / "README.md",
            project / "site" / "index.html",
        ]
        for path in public_surfaces:
            content = path.read_text(encoding="utf-8")
            with self.subTest(page=path.name):
                for phrase in forbidden_phrases:
                    self.assertNotIn(phrase, content)
                for database in unsupported_databases:
                    self.assertNotIn(database, content)
                self.assertIsNone(
                    raw_revision.search(content),
                    f"{path.name}: public documentation must link by release version, not raw revisions",
                )

    def test_example_markers_are_hidden_in_site_and_wiki(self):
        for page in self.documentation.pages:
            html = self.documentation.html(page)
            self.assertNotIn("arkdb-example:", html)
            renderer, _, _ = self.documentation.parsed(page)
            wiki_html = renderer.render(self.documentation.wiki_markdown(page))
            self.assertNotIn("arkdb-example:", wiki_html)

    def test_connection_inputs_and_crud_sequence_are_explicit(self):
        connection = self.documentation.source.joinpath("Connections.md").read_text(encoding="utf-8")
        for setting in ("host", "port", "database", "user", "caPemPath"):
            self.assertRegex(connection, rf"const {setting}: (?:string|number) = ")
        for mapping in ("config.host = host", "config.port = port", "config.defaultSchema = database",
                        "config.user = user", "password: string = passwordFromUi"):
            self.assertIn(mapping, connection)
        self.assertIn("SslMode.VERIFY_IDENTITY", connection)
        self.assertIn("await connection.close()", connection)
        self.assertIn("this.primaryFailure = primary", connection)
        self.assertIn("this.cleanupFailure = cleanup", connection)

        queries = self.documentation.source.joinpath("Queries.md").read_text(encoding="utf-8")
        _, tokens, _ = self.documentation.parsed(self.documentation.by_source["Queries.md"])
        call = next(token.content for token in tokens if token.type == "fence" and
                    "export async function runCrudExample(" in token.content)
        operations = re.findall(r"await (createSampleTable|insertSampleRows|readSampleRows|"
                                r"updateSampleRow|deleteSampleRow)\(connection\)", call)
        self.assertEqual(operations, ["createSampleTable", "insertSampleRows", "readSampleRows",
                                     "updateSampleRow", "readSampleRows", "deleteSampleRow",
                                     "readSampleRows"])
        self.assertIn("CREATE TEMPORARY TABLE arkdb_sample_inventory", queries)
        self.assertNotIn("DROP TABLE", queries)
        self.assertIn("CREATE TEMPORARY TABLES", queries)
        self.assertIn("result.truncated", queries)
        self.assertIn("1 | banana | 200", queries)
        self.assertIn("按上述顺序执行后，应得到", queries)

    def test_release_lifecycle_boundaries_are_explicit(self):
        advanced = self.documentation.source.joinpath(
            "Advanced-Execution.md").read_text(encoding="utf-8")
        self.assertIn("`done` 只表示游标已经结束并释放连接所有权", advanced)
        self.assertIn("不证明服务器结果已经完整读完", advanced)
        self.assertIn("累计 `maxRows` 或 `maxResultBytes` 恰好用尽", advanced)
        self.assertIn("非空批处理要求会话事务状态已知", advanced)
        self.assertIn("不能在已有事务中执行", advanced)
        self.assertIn("普通结果集仍可能返回 `truncated = true`", advanced)
        self.assertIn("无论参数是否位于注释内，这些可执行注释都会导致校验失败", advanced)

        connections = self.documentation.source.joinpath(
            "Connections.md").read_text(encoding="utf-8")
        self.assertIn("明确拒绝重置（包括返回 `Unsupported`）", connections)
        self.assertIn("连接仍保持重置前的会话状态", connections)
        self.assertIn("应关闭这条连接，不要将其重新放回池中", connections)

        getting_started = self.documentation.source.joinpath(
            "Getting-Started.md").read_text(encoding="utf-8")
        self.assertIn("`configureOptionalSession(config)` 必须在把配置交给工厂创建连接前调用",
                      getting_started)
        self.assertIn("`selectBoundValue()` 只能在 `connect()` 完成后调用",
                      getting_started)

        configuration = self.documentation.source.joinpath(
            "Configuration-Reference.md").read_text(encoding="utf-8")
        self.assertIn("`MySqlCursorOptions` 直接继承 `QueryOptions`", configuration)
        self.assertIn("`MySqlTransactionOptions` 只包含事务属性，没有 `queryOptions`", configuration)

        transactions = self.documentation.source.joinpath(
            "Transactions.md").read_text(encoding="utf-8")
        self.assertIn("`autocommit` 必须为 `true`", transactions)
        self.assertIn("只在事务回调执行期间有效", transactions)
        self.assertIn("在回调返回前 `await` 完成所有会话操作", transactions)

        architecture = self.documentation.source.joinpath(
            "Architecture.md").read_text(encoding="utf-8")
        self.assertIn("如果回调结束时仍有操作正在进行", architecture)
        self.assertIn("随后尝试回滚并让 `run()` 抛错", architecture)

    def test_postgres_lifecycle_and_api_boundaries_are_explicit(self):
        pg_fixture = json.loads((FIXTURES / "arkdb-postgres-1.0.0-examples.json").read_text(encoding="utf-8"))
        self.assertRegex(pg_fixture.get("harSha256", ""), r"^[0-9a-f]{64}$")

        connections = self.documentation.source.joinpath(
            "PostgreSQL-Connections.md").read_text(encoding="utf-8")
        self.assertIn("VERIFY_FULL", connections)
        self.assertIn("不会静默降级", connections)
        self.assertIn("allowCleartextPassword", connections)
        self.assertIn("SET search_path", connections)
        self.assertIn("$user", connections)
        self.assertIn("重新连接", connections)
        self.assertIn("在 `VERIFY_FULL` 模式下，如果证书主机名（SAN/CN）与 `host` 不匹配", connections)

        architecture = self.documentation.source.joinpath(
            "Architecture.md").read_text(encoding="utf-8")
        self.assertIn("`REQUIRED` 仅加密不校验服务端身份", architecture)
        self.assertIn("`VERIFY_CA` 校验证书链", architecture)
        self.assertIn("`VERIFY_FULL` 同时校验主机名", architecture)

        queries = self.documentation.source.joinpath(
            "PostgreSQL-Queries-and-Streaming.md").read_text(encoding="utf-8")
        self.assertIn("$1", queries)
        self.assertIn("quotePostgresIdentifier", queries)
        self.assertIn("63", queries)
        self.assertIn("提前关闭", queries)
        self.assertIn("不会限制服务端 DML", queries)
        self.assertIn("COPY", queries)
        self.assertIn("CopyFail", queries)
        self.assertIn("超过默认的 `maxResultBytes`", queries)
        self.assertIn("`prepared.execute()`", queries)

        transactions = self.documentation.source.joinpath(
            "PostgreSQL-Transactions-and-Cancellation.md").read_text(encoding="utf-8")
        self.assertIn("Serializable", transactions)
        self.assertIn("readOnly", transactions)
        self.assertIn("deferrable", transactions)
        self.assertIn("failed_transaction", transactions)
        self.assertIn("CancelRequest", transactions)
        self.assertIn("57014", transactions)
        self.assertIn("statementTimeoutMs", transactions)
        self.assertIn("不适用于 `query()`", transactions)
        self.assertIn("静态返回类型为 `DatabaseSessionStatus`", transactions)
        self.assertIn("class PostgresQueryObservation", transactions)
        self.assertIn("class PostgresCancellationFailure", transactions)
        self.assertNotIn("let queryFailure: Object | null = null;", transactions)

        metadata = self.documentation.source.joinpath(
            "PostgreSQL-Metadata.md").read_text(encoding="utf-8")
        self.assertIn("features.metadata", metadata)
        self.assertIn("DbObjectKind.Event", metadata)
        self.assertIn("不支持服务器指标", metadata)

        types_errors = self.documentation.source.joinpath(
            "PostgreSQL-Types-Errors-and-Compatibility.md").read_text(encoding="utf-8")
        self.assertIn("PostgresError", types_errors)
        self.assertIn("TLS_HOSTNAME_MISMATCH", types_errors)
        self.assertIn("nativeCode", types_errors)
        self.assertIn("int8", types_errors)
        self.assertIn("bigint", types_errors)
        self.assertIn("bytea", types_errors)
        self.assertIn("Uint8Array", types_errors)
        self.assertIn("包内局部", types_errors)

        worker = self.documentation.source.joinpath(
            "Worker-Integration.md").read_text(encoding="utf-8")
        self.assertIn("dual-har-client", worker)
        self.assertIn("instanceof", worker)
        self.assertIn("包内局部", worker)

    def test_old_page_routes_titles_and_heading_links_remain_available(self):
        legacy = json.loads((FIXTURES / "arkdb-legacy-routes.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            build_site(self.manual.source, root / "site", manual=self.manual)
            export_wiki(self.manual.source, root / "wiki", manual=self.manual)
            for previous in legacy:
                with self.subTest(source=previous["source"]):
                    page = self.documentation.by_source[previous["source"]]
                    self.assertEqual(page.slug, previous["slug"])
                    self.assertEqual(page.title, previous["title"])
                    html = root / "site" / previous["slug"] / "index.html"
                    self.assertTrue(html.is_file())
                    rendered = Page(html)
                    for identifier in previous["anchors"]:
                        self.assertIn(identifier, rendered.ids, f"Missing old heading link: {identifier}")
                    name = previous["title"] if previous["slug"] else "Home"
                    self.assertTrue((root / "wiki" / (name + ".md")).is_file())

    def test_generated_manual_links_resolve_and_tasks_are_within_two_steps(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            build_site(self.manual.source, root, manual=self.manual)
            asset_urls = {
                self.manual.site_path + path for path in self.documentation.assets()
            }
            pages = {
                page.site_url: Page(root / page.slug / "index.html")
                for page in self.documentation.pages
            }
            edges = {route: set() for route in pages}
            for route, page in pages.items():
                for reference in page.references:
                    url = urlsplit(reference)
                    if url.scheme or url.netloc:
                        continue
                    target = unquote(url.path) or route
                    if not target.startswith("/arkdb/"):
                        continue
                    if target in asset_urls:
                        self.assertTrue(
                            (root / target.removeprefix(self.manual.site_path)).is_file(),
                            f"{route}: missing asset {reference}",
                        )
                        continue
                    if target == ARKDB_VIEWER_ROUTE:
                        self.assertTrue((root / "architecture" / "explore" / "index.html").is_file())
                        continue
                    self.assertIn(target, pages, f"{route}: missing target {reference}")
                    if url.fragment:
                        self.assertIn(unquote(url.fragment), pages[target].ids,
                                      f"{route}: missing heading target {reference}")
                    edges[route].add(target)
            reachable = {"/arkdb/"}
            for _ in range(2):
                reachable |= {target for route in tuple(reachable) for target in edges[route]}
            for page in self.documentation.pages:
                if page.in_navigation:
                    self.assertIn(page.site_url, reachable)
                else:
                    self.assertTrue(
                        any(page.site_url in targets for route, targets in edges.items()
                            if route != page.site_url),
                        f"Retained page has no incoming content link: {page.site_url}",
                    )

    def test_architecture_svg_is_static_accessible_and_shared_by_site_and_wiki(self):
        page = self.documentation.by_source["Architecture.md"]
        self.assertTrue(page.in_navigation)
        self.assertIn("(Architecture.md)", self.documentation.by_source["Home.md"].content)
        asset = "assets/arkdb-architecture.svg"
        source = self.manual.source.joinpath(asset).read_bytes()
        svg = ET.fromstring(source)
        namespace = {"svg": "http://www.w3.org/2000/svg"}
        self.assertEqual(svg.tag, "{http://www.w3.org/2000/svg}svg")
        self.assertEqual(svg.get("role"), "img")
        self.assertEqual(svg.get("focusable"), "false")
        title = svg.find("svg:title", namespace)
        description = svg.find("svg:desc", namespace)
        self.assertIsNotNone(title)
        self.assertIsNotNone(description)
        self.assertEqual(svg.get("aria-labelledby"),
                         title.get("id") + " " + description.get("id"))
        self.assertIn("MySqlConnection", description.text)
        self.assertIn("KILL QUERY", description.text)
        self.assertIn("PostgresConnection", description.text)
        self.assertIn("CancelRequest", description.text)
        self.assertIn("prefers-color-scheme", source.decode("utf-8"))
        for element in svg.iter():
            self.assertNotIn(element.tag.rsplit("}", 1)[-1],
                             ("script", "foreignObject", "iframe", "animate", "animateTransform"))
            self.assertIn(element.get("role"), (None, "img", "presentation", "none"))
            self.assertNotEqual(element.get("focusable"), "true")
            for attribute in ("tabindex", "accesskey", "aria-pressed", "aria-expanded",
                              "aria-controls", "aria-haspopup", "aria-keyshortcuts"):
                self.assertNotIn(attribute, element.attrib)
            for attribute, value in element.attrib.items():
                self.assertFalse(attribute.lower().startswith("on"))
                if attribute.rsplit("}", 1)[-1] == "href":
                    self.assertTrue(value.startswith("#"), "SVG references must remain local")
            if element.tag.endswith("}style"):
                for target in re.findall(r"url\(\s*['\"]?([^)'\"\s]+)", element.text or ""):
                    self.assertTrue(target.startswith(("#", "data:")),
                                    "SVG styles must not fetch external assets")

        provenance = json.loads(svg.find("svg:metadata", namespace).text)
        self.assertEqual(provenance["repository"], "https://github.com/OrcaSQL-Workbench/ArkDB")
        self.assertRegex(provenance["revision"], r"^[a-f0-9]{40}$")
        _, tokens, _ = self.documentation.parsed(page)
        source_links = [
            child.attrGet("href")
            for token in tokens for child in token.children or []
            if child.type == "link_open" and
            child.attrGet("href").startswith(provenance["repository"] + "/blob/")
        ]
        self.assertTrue(source_links, "Architecture guide must link to source evidence")
        allowed_prefixes = (
            provenance["repository"] + "/blob/mysql-v1.1.0/",
            provenance["repository"] + "/blob/pgsql-v1.0.0/",
        )
        seen_tags = set()
        for link in source_links:
            self.assertTrue(
                link.startswith(allowed_prefixes),
                f"Source link must use a documented release tag: {link}",
            )
            seen_tags.add("mysql-v1.1.0" if "/blob/mysql-v1.1.0/" in link else "pgsql-v1.0.0")
        self.assertEqual(seen_tags, {"mysql-v1.1.0", "pgsql-v1.0.0"})

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            build_site(self.manual.source, root / "site", manual=self.manual)
            export_wiki(self.manual.source, root / "wiki", manual=self.manual)
            rendered = Page(root / "site" / page.slug / "index.html")
            self.assertIn(self.manual.site_path + asset, rendered.references)
            wiki = (root / "wiki" / (page.wiki_name + ".md")).read_text(encoding="utf-8")
            self.assertIn("](" + asset + ")", wiki)
            for surface in ("site", "wiki"):
                self.assertEqual((root / surface / asset).read_bytes(), source)

    def test_architecture_svg_labels_meet_aa_contrast_in_each_theme(self):
        svg = ET.fromstring(self.manual.source.joinpath(
            "assets/arkdb-architecture.svg").read_bytes())
        namespace = {"svg": "http://www.w3.org/2000/svg"}
        css = "\n".join(element.text or "" for element in svg.findall("svg:style", namespace))
        fills = dict(re.findall(r"(?m)^\.([\w-]+) \{ fill: ([^;]+);", css))
        parents = {child: parent for parent in svg.iter() for child in parent}
        themes = {
            "automatic-dark": r"(?m)^:root, svg \{([^{}]+)\}",
            "automatic-light": r"(?m)^@media \(prefers-color-scheme: light\) \{ :root, svg \{([^{}]+)\}",
            "explicit-dark": r'(?m)^svg\[data-theme="dark"\] \{([^{}]+)\}',
            "explicit-light": r'(?m)^svg\[data-theme="light"\] \{([^{}]+)\}',
        }

        def color(value, palette):
            if value.startswith("var("):
                value = palette[value[4:-1]]
            if re.fullmatch(r"#[a-fA-F0-9]{6}", value):
                return tuple(int(value[index:index + 2], 16) / 255 for index in (1, 3, 5)) + (1,)
            match = re.fullmatch(r"rgba\((\d+), (\d+), (\d+), ([\d.]+)\)", value)
            self.assertIsNotNone(match, f"Unsupported SVG contrast color: {value}")
            return tuple(int(match[index]) / 255 for index in (1, 2, 3)) + (float(match[4]),)

        def composite(foreground, background):
            return tuple(foreground[index] * foreground[3] +
                         background[index] * (1 - foreground[3]) for index in range(3))

        def luminance(rgb):
            linear = [channel / 12.92 if channel <= 0.04045
                      else ((channel + 0.055) / 1.055) ** 2.4 for channel in rgb]
            return sum(channel * weight for channel, weight in
                       zip(linear, (0.2126, 0.7152, 0.0722)))

        def fill(element, palette):
            values = [fills[name] for name in element.get("class", "").split() if name in fills]
            self.assertEqual(len(values), 1, f"Expected one SVG fill for {element.attrib}")
            return color(values[0], palette)

        for theme, pattern in themes.items():
            with self.subTest(theme=theme):
                match = re.search(pattern, css)
                self.assertIsNotNone(match, f"Missing SVG palette: {theme}")
                palette = dict(re.findall(r"(--[\w-]+): ([^;]+);", match[1]))
                failures = []
                labels = svg.findall(".//svg:text", namespace)
                self.assertTrue(labels)
                for text in labels:
                    parent = parents[text]
                    self.assertNotIn("transform", parent.attrib)
                    background = color(palette["--bg"], palette)[:3]
                    x, y = float(text.get("x")), float(text.get("y"))
                    for sibling in parent:
                        if sibling is text:
                            break
                        if sibling.tag == "{http://www.w3.org/2000/svg}rect":
                            left, top = float(sibling.get("x")), float(sibling.get("y"))
                            right = left + float(sibling.get("width"))
                            bottom = top + float(sibling.get("height"))
                            if left <= x <= right and top <= y <= bottom:
                                background = composite(fill(sibling, palette), background)
                    foreground = composite(fill(text, palette), background)
                    light, dark = sorted((luminance(foreground), luminance(background)), reverse=True)
                    ratio = (light + 0.05) / (dark + 0.05)
                    if ratio < 4.5:
                        failures.append(f"{text.text}: {ratio:.2f}:1")
                self.assertEqual(failures, [], f"SVG labels below WCAG AA 4.5:1 in {theme}")

    def test_driver_sections_are_collapsible_and_open_only_for_active_driver(self):
        self.assertEqual(
            self.documentation.collapsible_sections,
            frozenset({"MySQL 驱动", "PostgreSQL 驱动"}),
        )
        workbench = Documentation(MANUALS["workbench"].source, MANUALS["workbench"])
        self.assertEqual(workbench.collapsible_sections, frozenset())

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            build_site(self.manual.source, root, manual=self.manual)

            def states(relative_path):
                nav = re.search(
                    r'<nav aria-label="ArkDB 开发者手册目录">(.*?)</nav>',
                    (root / relative_path).read_text(encoding="utf-8"),
                    re.DOTALL,
                ).group(1)
                for static_section in ("开始使用", "故障排查", "源码与构建"):
                    self.assertIn(f'<h2 class="docs-navigation-section">{static_section}</h2>', nav)
                matches = re.findall(
                    r'<details class="docs-navigation-group"( open)?><summary class="docs-navigation-section">'
                    r'<span class="docs-navigation-section-label">(.*?)</span>',
                    nav,
                )
                return {label: bool(opened) for opened, label in matches}

            self.assertEqual(states("index.html"), {"MySQL 驱动": False, "PostgreSQL 驱动": False})
            self.assertEqual(states("getting-started/index.html"), {"MySQL 驱动": True, "PostgreSQL 驱动": False})
            self.assertEqual(
                states("transactions-and-cancellation/index.html"),
                {"MySQL 驱动": True, "PostgreSQL 驱动": False},
            )
            self.assertEqual(
                states("postgresql-getting-started/index.html"),
                {"MySQL 驱动": False, "PostgreSQL 驱动": True},
            )
            self.assertEqual(states("troubleshooting/index.html"), {"MySQL 驱动": False, "PostgreSQL 驱动": False})


if __name__ == "__main__":
    unittest.main()
