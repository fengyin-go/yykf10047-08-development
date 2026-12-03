"""pytest 全局夹具：让测试使用独立的临时 SQLite，避免污染运行期仓库数据库。

若外部验收已设置 WORKBENCH_DB，则尊重外部配置。
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TEST_DB = Path(tempfile.mkdtemp(prefix="workbench-pytest-")) / "workbench.sqlite3"
os.environ.setdefault("WORKBENCH_DB", str(_TEST_DB))
