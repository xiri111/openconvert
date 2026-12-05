# OpenConvert

把 CSV 表格转换成需要的格式：一条命令转 JSON，装一个插件就能转 Markdown。核心不认识任何具体格式，扩展只依赖公开契约。

```text
openconvert convert -i samples/学生.csv -f json -o 结果.json
已转换：12 条记录，4 列，耗时 0.01 秒，输出到 结果.json（1.3 KB）
```

## 状态

0.1.0 已可用：核心读取、内置 JSON 导出、独立 Markdown 插件、命令行与原子写全部就位，
测试与 CI 齐备。发布内容与校验值见交付包内的 `release/RELEASE.md`（仓库外，随提交 ZIP 提供）。

## 用户、场景与范围

**谁**：要把 CSV 表格交给程序或文档继续用的人——整理实验数据的学生、把导出的名单贴进文档的同事。

**一条完整路径**：`samples/学生.csv`（12 行 4 列）→ 读取层统一成 Table（补列、表头去重、空值归一、BOM 与编码处理）→ 按 `-f` 选导出器（内置 JSON；装了插件多一个 Markdown）→ 原子写盘 → 一行摘要（条数、列数、耗时、大小）。任何一步失败都给一行提示加退出码，不吐 traceback。

**范围边界（本次不做）**：Excel / TSV / 数据库输入；字段类型推断与映射规则配置；GUI 或 Web 界面；插件热加载；一次导出多种格式。

## 安装

需要 Python 3.11 及以上。

```bash
git clone https://github.com/xiri111/openconvert.git
cd openconvert
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # macOS / Linux：source .venv/bin/activate
python -m pip install -e ".[dev]"     # 只装运行依赖时去掉 [dev]
```

装完验证：

```bash
openconvert --version                 # openconvert 0.1.0
openconvert formats                   # 列出可用格式
```

## 用法

### 转换

```bash
openconvert convert -i samples/学生.csv -f json -o 结果.json
```

输出四要素固定：条数、列数、耗时、文件大小。

| 参数 | 含义 | 默认值 |
|---|---|---|
| `-i`, `--input` | 输入 CSV 路径 | 必填 |
| `-f`, `--format` | 目标格式，取自 `formats` | 必填 |
| `-o`, `--output` | 输出文件路径 | 必填 |
| `--overwrite` | 目标已存在时允许覆盖 | 关闭 |
| `--encoding` | 输入文件编码 | `utf-8` |
| `--quiet` | 只输出错误，不打印摘要与警告 | 关闭 |

三个常见细节：

- **默认不覆盖**。目标已存在会拒绝并提示，确认要覆盖时加 `--overwrite`：
  ```bash
  openconvert convert -i samples/学生.csv -f json -o 结果.json --overwrite
  ```
- **不会写半截文件**。内容先写目标同目录下的临时文件，成功后改名；任何步骤失败都清理临时文件，已存在的目标保持原样。
- **不许写回源文件**。`-o` 与 `-i` 指向同一文件时直接拒绝，避免把输入覆盖掉。

### 查看可用格式

```bash
openconvert formats
```

```text
可用格式（2 个）：

  格式      显示名          来源    契约版本
  json      JSON            内置    v1
  markdown  Markdown 表格   第三方  v1
```

只装核心时只有 `json`；装上 Markdown 插件后多出 `markdown`，卸载后消失。

### 版本

```bash
openconvert --version
```

输出与发布 Tag 一致的版本号；也可以 `python -m openconvert ...`，行为相同。

## 退出码

| 退出码 | 含义 | 典型场景 |
|---|---|---|
| 0 | 成功 | 转换完成并打印摘要 |
| 2 | 参数或前置条件不满足 | 输入文件不存在、`-f` 格式不存在、`--encoding` 编码名不认识、目标已存在、输出与输入相同、少写参数 |
| 3 | 读取或导出失败 | CSV 解码失败、导出器抛 `ExporterError` |
| 4 | 写盘失败 | 临时文件写入或改名失败 |

错误信息全部走标准错误，一行一句人话，例如：

```text
错误：未知格式 'yaml'，可用格式：json、markdown
错误：输入文件不存在：不存在.csv
错误：目标已存在：结果.json（加 --overwrite 才会覆盖）
```

## 核心与扩展

**核心**负责“读进来、规范化、选导出器、写出去”，不认识任何具体格式。**扩展**负责“怎么把这个表写成某种格式”，只依赖契约模块 `src/openconvert/exporter_api.py`。

| 能力 | 来源 | 是否需要安装 |
|---|---|---|
| JSON 导出 | 内置导出器（随核心发布） | 不需要 |
| Markdown 导出 | 独立扩展 `plugins/openconvert-md/` | 需要 |

### 装上与卸载

```bash
# 安装（发布包上架前用本地路径）
python -m pip install ./plugins/openconvert-md

# 看已发现的格式与来源
openconvert formats

# 卸载：格式消失，JSON 导出不受影响
python -m pip uninstall -y openconvert-md
```

格式由标准库 `entry_points(group="openconvert.exporters")` 发现：装上就出现、卸载就消失，**不需要重启配置或修改主程序**。

### 自己写一个导出器

1. 实现 `Exporter`：四个属性（`api_version`、`format_name`、`display_name`、`suffix`）和一个方法 `export(table, out)`；
2. 在 `pyproject.toml` 里声明入口点：

```toml
[project.entry-points."openconvert.exporters"]
csv2sql = "your_pkg.exporter:SqlExporter"
```

3. 打 wheel 安装：`python -m build && pip install dist/*.whl`。

约定（违反会导致行为与文档不一致）：

- **不碰文件系统**：只往 `out` 流写文本，临时文件与改名由核心的 `writer.py` 负责；
- **不做数据清洗**：列补齐、表头去重、空值归一都已在读取层完成；
- **不打印**：所有提示由 CLI 统一输出，否则 `--quiet` 会漏；
- **失败只抛 `ExporterError(code, message)`**：核心据此映射退出码并把 `message` 展示给用户。

契约细节见 [docs/CONTRACT.md](docs/CONTRACT.md)，叙述版见 `docs/OpenConvert.docx` 第 4 章。

### 核验“接入时核心源码没改”

```bash
git status --porcelain                     # 安装插件、跑完转换后应为空
grep -rin "markdown" src/ 2>/dev/null      # 核心源码里不应出现该格式名
python -c "import glob,zipfile; print([n for n in zipfile.ZipFile(glob.glob('plugins/*/dist/*.whl')[0]).namelist() if n.startswith('openconvert/')])"
# 期望输出 []：插件 wheel 里不含任何核心文件
```

## 开发与测试

```bash
python -m pytest -q        # 核心单元 + 命令行集成 + 插件测试
ruff check .               # 风格与静态检查
```

- `tests/test_reader.py`、`tests/test_table.py`、`tests/test_registry.py`：读取与契约（成员1）
- `tests/test_writer.py`、`tests/test_cli.py`：写盘与命令行（成员3）
- `plugins/openconvert-md/tests/`：插件契约测试（成员2）

插件测试在未安装插件时整体跳过，不会误报失败；`plugins/openconvert-md/` 下单独跑 `python -m pytest` 也可以。

### 缺陷注入演练

```bash
python tools/defect_drill.py        # 约 2 秒
```

脚本把插件目录复制到临时目录，在**副本**里依次注入 3 处缺陷（竖线不转义、反斜杠不转义、换行不转 `<br>`），
每次跑一遍插件测试并断言"对应用例确实变红"，最后回到原代码确认全部通过；
结束时会用 SHA-256 复核仓库源码未被改动。用于证明测试不是摆设，可随时复现或现场演示。

## 发布

版本号同时出现在 `pyproject.toml`、`src/openconvert/__init__.py` 与 Git Tag 上，三者由测试保证一致（`test_版本号与pyproject一致`）。

```bash
python -m build                                   # 核心 sdist + wheel → dist/
python -m build plugins/openconvert-md --outdir plugins/openconvert-md/dist
```

发布的文件名与 SHA256 记录在交付包内的 `release/RELEASE.md`（仓库外，避免为记录最终 SHA 再改已发布的仓库）；在空目录解压/安装后按本文“安装”“用法”各跑一遍即可复现。

## 已知限制

- 只支持 CSV 输入，Excel / TSV 需先另存为 CSV；
- 整表读入内存，百万行级文件占用较高；
- 不做类型推断，所有值保留为字符串（`001` 不会变成 `1`）；
- Markdown 里成对反引号会被渲染成行内代码，`<` `>` 会被当作 HTML；
- 插件无依赖隔离，约定插件不引入第三方依赖。

## 团队与分工

| 成员 | 负责 | 主要交付 |
|---|---|---|
| 成员1 | 数据怎么进来、插件怎么被找到 | 契约、读取、记录模型、插件发现 |
| 成员2 | 数据怎么写出去 | Markdown 独立扩展、插件测试与打包 |
| 成员3 | 用户看到什么、能否交付 | CLI、原子写、CI、发布 |

契约细节见 [docs/CONTRACT.md](docs/CONTRACT.md)，设计取舍见 [docs/OpenConvert.docx](docs/OpenConvert.docx)；本节不重复。

## 协作与贡献入口

- **分支与 PR**：`feat/*`、`fix/*`、`docs/*`，一个 PR 只做一件事；正文固定写「做了什么 / 怎么验证」，不写空话。
- **审查与合并**：任何改动至少一名其他成员看过再合；审查针对行为、边界、失败处理和测试，只写 LGTM 不算审查。合并由有 push 权限的成员执行（仓库 owner 是成员2，成员1 是协作者）。
- **代表性记录**：
  - PR #1（Markdown 插件，成员2）——成员1 审查指出 `_cell()` 只转义 `|`、不管反斜杠：输入 `x\|y` 会输出 `x\\|y`，GFM 把 `\\` 当字面反斜杠，竖线重新变成列分隔符、整行错位。作者按意见改成「先 `\`→`\\` 再 `|`→`\|`」，补 2 条用例（`d8f3277`），复核 15 条用例通过后合并。
  - PR #10（缺陷注入演练脚本，成员2）——成员1 本机实跑，5 行判定全 OK、结束时源码 SHA-256 未变，合并；同时留 2 条稳健性建议（判定条件别只看“用例名出现”、注入片段别依赖源码书写顺序）。
  - PR #6（核心）、#5（插件异常归一）、#8（CI 修复）由成员1 提交，PR #7 把 `feat/cli` 整合进 main；合并过程与逐条验证见各 PR 时间线。
- 平台记录可直接访问：<https://github.com/xiri111/openconvert/pulls?q=is%3Apr>；本地也可用 `git log --merges` 追溯每次合并。

## 成员贡献与AI核验

| 姓名/学号 | 本人实质改动及 Commit/PR | 审查他人的改动及结果 | 关键决策与AI核验 |
|---|---|---|---|
| 张欣博（成员1，学号：2023302111013） | 统一 Table 与读取层、契约 `exporter_api` 与 `docs/CONTRACT.md`、插件发现与调度、运行期异常归一；PR #6、#5、#8、#13，提交 `debf45c`、`6bd68a2`、`d24b057`、`d2dad85` | PR #1：指出反斜杠转义缺陷并给出修法，复核 `d8f3277` 后同意合并；PR #10：本机实跑复核后合并，留 2 条改进建议；PR #7：审查命令行与原子写，指出未知编码漏 traceback（退出码 1）与 `--quiet` 抑制不住插件加载告警，两条均给出复现与修法 | 采用 AI 建议「插件抛出的任意异常在 registry 统一包成 `ExporterError`，由 CLI 映射退出码 3」；验证方式：装一个抛 `RuntimeError` 的测试插件，实际输出一行 `错误：导出失败：插件 'boom' 执行失败：插件内部炸了`、退出码 3、无残留临时文件，`tests/test_registry.py` 新增 5 条用例；结论：提示与设计文档 4.6 一致，采纳 |
| 张佳乐（成员2，学号：2024302111398） | Markdown 独立扩展（入口点声明、契约测试 15 条）、系统设计文档 18 页 8 章 2 图、README 扩展章、反斜杠规则补文档、缺陷注入脚本；PR #1、#2、#4、#9、#10、#12 | 评审 PR #11：指出「删除了 `docs/RELEASE.md`，但 `tools/build_design.py` 与生成的 `docs/OpenConvert.docx` 仍引用它」，作者已按建议在 PR #12 修复；结论见 PR #11 评审记录 | AI 起草了接口需求单、插件测试骨架与部分文档；本人逐条核对契约字段（`Table` / `ExporterError` / `Exporter` / `PLUGIN_API_VERSION`），并用真契约跑 15 条测试全过、删掉竖线转义后对应用例变红，验证测试确实有效；结论：骨架与测试采用，文档按实现修订（补反斜杠规则、说明 `suffix` 暂不参与调度），错误码命名按成员1 的实现调整 |
| 吴俣（成员3，学号：2024302111076） | 命令行与原子写、命令行集成测试、CI 与发布准备；`feat/cli` 提交 `f3105a7`、`0b69ec9`，经 PR #7 合入 main | 评审 PR #6（核心 `feat/core`）：指出 `discover()` 在 `try` 外实例化插件，构造函数抛异常会让 `formats`/`convert` 整体崩溃，违反「坏插件只跳过」的契约；附「构造即失败」插件复现与修复建议，结论见 PR #6 评审记录 | AI 建议「写入先落同目录临时文件、成功后改名、失败清理」，采纳；验证方式：删掉 `writer.py` 里清理临时文件的一行后，`test_回调失败时目标原样` 与 `test_写入失败退出码4且无临时文件残留` 同时变红，恢复后测试全绿，说明用例确实能抓到缺陷；结论：原子写与退出码 0/2/3/4 与设计文档 4.6 一致，采纳 |

## 许可证

MIT License，全文见 [LICENSE](LICENSE)。选它的理由：单人可维护的纯 Python 库，希望被自由复用与二次分发；MIT 只要求保留版权声明，没有 copyleft 传染。关键依赖只有标准库（PSF 许可）与开发期的 pytest、ruff、build（均为 MIT），无运行时第三方依赖，因此没有额外的第三方声明义务。
