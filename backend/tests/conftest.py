import json
import os
import tempfile

os.environ.setdefault("数据目录", tempfile.mkdtemp(prefix="析钉测试-"))

import pytest

from app.db import 连接, 库路径, 预置目录
from app.modules import 析钉栈, 悬空键收口


@pytest.fixture()
def 库():
    if 库路径.exists():
        库路径.unlink()
    c = 连接()
    析钉栈.初始化(c)
    析钉栈.清场归零(c)
    悬空键收口.初始化(c)
    yield c
    c.close()


def 读预置(名: str) -> dict:
    return json.loads((预置目录 / 名 / "预置.json").read_text(encoding="utf-8"))


def 落预置(c, 预置: dict) -> None:
    for r in 预置.get("正缓存格", []):
        c.execute(
            "INSERT INTO 正缓存格(格号,名键,应答摘要,TTL秒,入时,态) VALUES(?,?,?,?,?,?)",
            (r["格号"], r["名键"], r["应答摘要"], r["TTL秒"], r["入时"], r["态"]),
        )
    for r in 预置.get("命中账", []):
        c.execute(
            "INSERT INTO 命中账(账号,问号,名键,命中态,时,悬空证号) VALUES(?,?,?,?,?,?)",
            (r["账号"], r["问号"], r["名键"], r["命中态"], r["时"], r.get("悬空证号")),
        )
    c.commit()
