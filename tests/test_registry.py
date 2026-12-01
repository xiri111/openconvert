"""注册表与插件发现用例。

覆盖：内置 JSON、按名调度、未知格式带可用列表、契约校验、
装上出现与卸载消失（用假入口点模拟，不依赖真实安装）。
"""

import io
import json
from pathlib import Path

import pytest

from openconvert.exporter_api import PLUGIN_API_VERSION, ExporterError, Table
from openconvert.exporters import JsonExporter
from openconvert.reader import read_csv
from openconvert.registry import (
    ExporterRegistry,
    UnknownFormatError,
    default_registry,
    discover,
)

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


class FakeEntryPoint:
    """模拟 importlib.metadata.EntryPoint。"""

    def __init__(self, name, target, error=None):
        self.name = name
        self._target = target
        self._error = error

    def load(self):
        if self._error is not None:
            raise self._error
        return self._target


class MarkdownExporter:
    api_version = PLUGIN_API_VERSION
    format_name = "markdown"
    display_name = "Markdown 表格"
    suffix = ".md"

    def export(self, table, out):
        out.write("| " + " | ".join(table.columns) + " |\n")
        for row in table.rows:
            out.write("| " + " | ".join(row) + " |\n")


def render(exporter, table):
    buffer = io.StringIO()
    exporter.export(table, buffer)
    return buffer.getvalue()


def test_内置json默认已注册():
    registry = ExporterRegistry()
    assert registry.formats == ("json",)
    assert registry.describe()[0].source == "内置"
    assert registry.describe()[0].api_version == PLUGIN_API_VERSION


def test_未知格式错误带可用格式列表():
    with pytest.raises(UnknownFormatError) as info:
        ExporterRegistry().get("docx")
    assert info.value.name == "docx"
    assert info.value.available == ("json",)
    assert "可用格式：json" in str(info.value)


def test_插件可注册并按名调度():
    registry = ExporterRegistry()
    registry.register(MarkdownExporter())
    assert registry.formats == ("json", "markdown")
    assert isinstance(registry.get("markdown"), MarkdownExporter)


def test_格式名重复被拒绝():
    registry = ExporterRegistry()
    registry.register(MarkdownExporter())
    with pytest.raises(ValueError, match="已被注册"):
        registry.register(MarkdownExporter())


def test_契约版本不匹配被拒绝():
    class Old:
        api_version = PLUGIN_API_VERSION + 1
        format_name = "old"
        display_name = "旧插件"
        suffix = ".txt"

        def export(self, table, out):
            return None

    with pytest.raises(ValueError, match="契约版本不匹配"):
        ExporterRegistry().register(Old())


@pytest.mark.parametrize("name", ["", " HTML ", "PDF"])
def test_格式名必须是小写非空(name):
    class Bad:
        api_version = PLUGIN_API_VERSION
        format_name = name
        display_name = ""
        suffix = ""

        def export(self, table, out):
            return None

    with pytest.raises(ValueError, match="format_name"):
        ExporterRegistry().register(Bad())


def test_缺少export方法被拒绝():
    class NoExport:
        api_version = PLUGIN_API_VERSION
        format_name = "noop"
        display_name = ""
        suffix = ""

    with pytest.raises(ValueError, match="没有可调用的 export"):
        ExporterRegistry().register(NoExport())


def test_装上插件后出现在格式表里():
    registry = discover(
        ExporterRegistry(), entry_points=[FakeEntryPoint("markdown", MarkdownExporter)]
    )
    assert "markdown" in registry.formats
    info = next(item for item in registry.describe() if item.name == "markdown")
    assert info.source == "第三方"
    assert info.display_name == "Markdown 表格"


def test_卸载后插件消失内置不受影响():
    registry = discover(ExporterRegistry(), entry_points=[])
    assert registry.formats == ("json",)
    with pytest.raises(UnknownFormatError):
        registry.get("markdown")


def test_插件导入失败只告警不中断():
    with pytest.warns(UserWarning, match="加载失败"):
        registry = discover(
            ExporterRegistry(),
            entry_points=[FakeEntryPoint("broken", None, error=ImportError("缺依赖"))],
        )
    assert registry.formats == ("json",)


def test_插件构造失败只告警不中断():
    """入口点 import 成功、但类实例化抛异常时，也只能跳过这一个插件。"""

    class Boom:
        api_version = PLUGIN_API_VERSION
        format_name = "boom"
        display_name = "构造即炸"
        suffix = ""

        def __init__(self):
            raise RuntimeError("构造函数需要参数")

        def export(self, table, out):
            return None

    with pytest.warns(UserWarning, match="加载失败"):
        registry = discover(ExporterRegistry(), entry_points=[FakeEntryPoint("boom", Boom)])
    assert registry.formats == ("json",)


def test_插件契约版本不对只告警不中断():
    class Future:
        api_version = PLUGIN_API_VERSION + 1
        format_name = "future"
        display_name = "未来插件"
        suffix = ""

        def export(self, table, out):
            return None

    with pytest.warns(UserWarning, match="不符合契约"):
        registry = discover(
            ExporterRegistry(), entry_points=[FakeEntryPoint("future", Future)]
        )
    assert registry.formats == ("json",)


def test_入口点名与format_name不一致只告警不中断():
    with pytest.warns(UserWarning, match="不一致"):
        registry = discover(
            ExporterRegistry(), entry_points=[FakeEntryPoint("md", MarkdownExporter)]
        )
    assert registry.formats == ("json",)


def test_默认注册表等于内置加已安装插件():
    assert default_registry().formats >= ("json",)


def test_内置json输出对象数组且键顺序等于列顺序():
    table = read_csv(SAMPLES / "学生.csv")
    text = render(JsonExporter(), table)
    payload = json.loads(text)
    assert len(payload) == 12
    assert list(payload[0]) == ["姓名", "学号", "班级", "分数"]
    assert payload[0]["姓名"] == "张三"
    assert text.endswith("\n")


def test_内置json空表输出空数组():
    table = read_csv(SAMPLES / "空表.csv")
    assert render(JsonExporter(), table) == "[]\n"


def test_插件通过输出流写文本不碰文件():
    table = Table(columns=("a", "b"), rows=(("1", "2"),))
    assert render(MarkdownExporter(), table).splitlines() == ["| a | b |", "| 1 | 2 |"]


def test_插件抛ExporterError原样保留code与message():
    err = ExporterError("EMPTY_TABLE", "没有可导出的列")
    assert err.code == "EMPTY_TABLE"
    assert str(err) == "没有可导出的列"


def test_未注册格式调度时带可用列表():
    with pytest.raises(UnknownFormatError) as info:
        ExporterRegistry().export("docx", Table(columns=("a",), rows=()), io.StringIO())
    assert info.value.available == ("json",)


def test_插件运行期抛非契约异常归一为一句人话():
    """插件违反契约（抛 RuntimeError）时由核心兜住，用户只看到一行提示。"""

    class Boom:
        api_version = PLUGIN_API_VERSION
        format_name = "boom"
        display_name = "崩溃格式"
        suffix = ".boom"

        def export(self, table, out):
            raise RuntimeError("插件内部炸了")

    registry = ExporterRegistry()
    registry.register(Boom())
    with pytest.raises(ExporterError) as info:
        registry.export("boom", Table(columns=("a",), rows=(("1",),)), io.StringIO())
    assert info.value.code == "PLUGIN_FAILED"
    assert info.value.message == "插件 'boom' 执行失败：插件内部炸了"
    assert isinstance(info.value.__cause__, RuntimeError)


def test_插件运行期抛ExporterError原样透传():
    class Empty:
        api_version = PLUGIN_API_VERSION
        format_name = "empty"
        display_name = "空表格式"
        suffix = ".empty"

        def export(self, table, out):
            raise ExporterError("EMPTY_TABLE", "没有可导出的列")

    registry = ExporterRegistry()
    registry.register(Empty())
    with pytest.raises(ExporterError) as info:
        registry.export("empty", Table(columns=("a",), rows=()), io.StringIO())
    assert info.value.code == "EMPTY_TABLE"
    assert info.value.message == "没有可导出的列"
    assert info.value.__cause__ is None


def test_中断信号不被吞掉():
    """只兜 Exception；Ctrl+C 一类 BaseException 必须照常向上抛。"""

    class Interrupting:
        api_version = PLUGIN_API_VERSION
        format_name = "intr"
        display_name = "中断格式"
        suffix = ".intr"

        def export(self, table, out):
            raise KeyboardInterrupt

    registry = ExporterRegistry()
    registry.register(Interrupting())
    with pytest.raises(KeyboardInterrupt):
        registry.export("intr", Table(columns=("a",), rows=()), io.StringIO())
