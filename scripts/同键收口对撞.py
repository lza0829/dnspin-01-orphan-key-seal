#!/usr/bin/env python3
"""同键收口对撞：连点两次≠双线程；真双线程收口失败闭，败方回包装空手。

用法：python3 scripts/同键收口对撞.py  （全绿退出码 0，见红退出码 1）
"""
from __future__ import annotations

import os
import sys
import tempfile
import threading
from pathlib import Path

根 = Path(__file__).resolve().parent.parent
os.environ["数据目录"] = tempfile.mkdtemp(prefix="析钉对撞-")
sys.path.insert(0, str(根 / "backend"))

from app.db import 连接  # noqa: E402
from app.modules import 析钉栈, 悬空键收口  # noqa: E402


def 新库(名键: str, 账号: tuple[str, ...] = ("账-撞-1",)):
    c = 连接()
    析钉栈.初始化(c)
    析钉栈.清场归零(c)
    悬空键收口.初始化(c)
    c.execute(
        "INSERT INTO 正缓存格(格号,名键,应答摘要,TTL秒,入时,态) VALUES(?,?,?,?,?,?)",
        ("正-撞-尸", 名键, "dig", 60, 1.0, "废"),
    )
    for i, 账 in enumerate(账号):
        c.execute(
            "INSERT INTO 命中账(账号,问号,名键,命中态,时) VALUES(?,?,?,?,?)",
            (账, f"问-撞-{i}", 名键, "权威回填", 2.0 + i),
        )
    c.commit()
    return c


def 连点两次() -> list[str]:
    """连点两次：幂等回放同一套证，不得冒充双线程冲突。"""
    失: list[str] = []
    键 = "tap.twice"
    c = 新库(键, ("账-点-1", "账-点-2"))
    r1 = 悬空键收口.收口(c, 键)
    样1 = 悬空键收口.样张(c, 键)
    r2 = 悬空键收口.收口(c, 键)
    if not (r1["ok"] and r2["ok"]):
        失.append("连点两次应双双为绿")
    if not r2.get("幂等"):
        失.append("第二次应判幂等回放")
    if r2.get("错码") == 悬空键收口.错码冲突:
        失.append("连点两次冒充双线程冲突")
    if r1["证号"] != r2["证号"]:
        失.append("幂等回放证号须与首次一致")
    if 悬空键收口.样张(c, 键) != 样1:
        失.append("幂等回放不得多钉证")
    c.close()
    return 失


def 真双线程() -> list[str]:
    """真双线程：同键并发收口，失败闭——一胜一败，败方空手。"""
    失: list[str] = []
    键 = "race.seal"
    主 = 新库(键)
    起跑 = threading.Barrier(2)
    撞完 = threading.Event()
    果: dict[str, dict] = {}

    def 甲():
        c = 连接()
        c.execute("BEGIN IMMEDIATE")  # 甲先占写锁
        起跑.wait()
        撞完.wait()  # 等乙撞锁
        c.rollback()
        果["甲"] = 悬空键收口.收口(c, 键)
        c.close()

    def 乙():
        c = 连接()
        起跑.wait()
        果["乙"] = 悬空键收口.收口(c, 键)  # 必撞甲的锁
        撞完.set()
        c.close()

    t甲 = threading.Thread(target=甲)
    t乙 = threading.Thread(target=乙)
    t甲.start()
    t乙.start()
    t甲.join()
    t乙.join()

    乙果 = 果["乙"]
    if 乙果["ok"] or 乙果.get("错码") != 悬空键收口.错码冲突:
        失.append("真双线程须失败闭：乙应判收口冲突")
    if "证号" in 乙果:
        失.append("败方回包装空手：乙不得带证")
    if not 果["甲"]["ok"] or not 果["甲"]["证号"]:
        失.append("甲应胜出并钉证")
    证行 = 主.execute(
        "SELECT COUNT(*) FROM 命中账 WHERE 名键=? AND 悬空证号 IS NOT NULL", (键,)
    ).fetchone()[0]
    if 证行 != 1:
        失.append("同键只许落一套证")
    if 悬空键收口.悬空徽(主) != 0:
        失.append("收口后悬空徽须灭")
    if not 悬空键收口.点验(主, 键)["ok"]:
        失.append("收口后点验须绿")
    主.close()
    return 失


def main() -> int:
    失: list[str] = []
    for 名, 招 in (("连点两次", 连点两次), ("真双线程", 真双线程)):
        try:
            错 = 招()
        except Exception as e:  # noqa: BLE001
            错 = [f"异常:{e!r}"]
        print(f"[{'绿' if not 错 else '红'}] {名}" + ("" if not 错 else "：" + "；".join(错)))
        失 += 错
    print("对撞结论：" + ("绿" if not 失 else "红"))
    return 0 if not 失 else 1


if __name__ == "__main__":
    sys.exit(main())
