"""内置 JSON 导出器。

按设计文档 6.2：对象数组、键为列名、值为字符串、缩进 2 空格、
UTF-8 无 BOM、末尾换行、0 条记录输出 ``[]``。

按分工由成员2 交付。实现只依赖 ``exporter_api`` 的公开契约，输出格式写死在
``docs/CONTRACT.md`` 与设计文档 6.2 节：对象数组、键为列名、值为字符串、
缩进 2 空格、UTF-8 无 BOM、末尾换行、0 条记录输出 ``[]``。
"""

import json
from typing import TextIO

from ..exporter_api import PLUGIN_API_VERSION, Table


class JsonExporter:
    api_version = PLUGIN_API_VERSION
    format_name = "json"
    display_name = "JSON"
    suffix = ".json"

    def export(self, table: Table, out: TextIO) -> None:
        records = [dict(zip(table.columns, row, strict=True)) for row in table.rows]
        out.write(json.dumps(records, ensure_ascii=False, indent=2) + "\n")
