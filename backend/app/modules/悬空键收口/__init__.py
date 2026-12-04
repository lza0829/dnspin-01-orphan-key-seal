"""悬空键收口：命中账权威回填账号悬空（正缓存格同键活行已没）时，收口钉证。

钉证方式（二选一已定）：命中账行内钉——证号直接钉进命中账行的「悬空证号」列，
不另起析核对旁听钉表；双钉混写当场红，本模块只写行内钉一处。

铁律：
- 收口提交与命中账改写同一事务、同成败；证（名键、账号、证号）必须能翻到。
- 证号前缀「悬收」，按名键串联条号：悬收-<名键>-NNN。
- 同名键真双线程收口失败闭（忙即让，不等锁），败方空手；连点两次走幂等回放。
- 寿期扫旁听、拉起清残都不得冒充已收口；只有行内钉的悬收证算数。
"""
from __future__ import annotations

import sqlite3
from typing import Any

证号前缀 = "悬收"
错码未收 = "悬空键未收"
错码冲突 = "收口冲突"
错码失败 = "收口失败"
_意图键 = "收口"


def 初始化(c) -> None:
    """补列（老库迁移）并保证半截脏意图行在场；可重复调用。"""
    列 = {r["name"] for r in c.execute("PRAGMA table_info(命中账)").fetchall()}
    if "悬空证号" not in 列:
        c.execute("ALTER TABLE 命中账 ADD COLUMN 悬空证号 TEXT")
    c.execute("INSERT OR IGNORE INTO 半截脏(键,脏) VALUES(?,0)", (_意图键,))
    c.commit()


def _证链(名键: str) -> str:
    return f"{证号前缀}-{名键}-"


def _证有效(名键: str, 证号: Any) -> bool:
    """证须链回本键：悬收-<本键>-NNN，断链/串键/缺号皆撕。"""
    if not isinstance(证号, str) or not 证号:
        return False
    链 = _证链(名键)
    if not 证号.startswith(链):
        return False
    尾 = 证号[len(链):]
    return len(尾) == 3 and 尾.isdigit()


def 未收悬空账号(c, 名键: str | None = None) -> list[dict[str, Any]]:
    """甲类悬空：命中账挂权威回填行，正格曾有行而今无同键活行，且未收成。"""
    sql = (
        "SELECT h.账号,h.名键,h.命中态,h.悬空证号,h.时 FROM 命中账 h"
        " WHERE h.命中态='权威回填'"
        " AND EXISTS (SELECT 1 FROM 正缓存格 g WHERE g.名键=h.名键)"
        " AND NOT EXISTS (SELECT 1 FROM 正缓存格 g WHERE g.名键=h.名键 AND g.态='活')"
    )
    参: list[Any] = []
    if 名键 is not None:
        sql += " AND h.名键=?"
        参.append(名键)
    sql += " ORDER BY h.时, h.账号"
    return [dict(r) for r in c.execute(sql, 参).fetchall()]


def 撕证账号(c, 名键: str | None = None) -> list[dict[str, Any]]:
    """乙类撕证：命中态已收（废/改挂）但证缺失或断链。"""
    sql = (
        "SELECT 账号,名键,命中态,悬空证号,时 FROM 命中账"
        " WHERE 命中态 IN ('废','改挂')"
    )
    参: list[Any] = []
    if 名键 is not None:
        sql += " AND 名键=?"
        参.append(名键)
    sql += " ORDER BY 时, 账号"
    return [
        dict(r)
        for r in c.execute(sql, 参).fetchall()
        if not _证有效(r["名键"], r["悬空证号"])
    ]


def 悬空徽(c) -> int:
    """悬空徽：未收悬空键数（按名键去重）。析情屏与核证同调本函数，同源禁手填。"""
    return len({r["名键"] for r in 未收悬空账号(c)})


def 收口半截脏(c) -> bool:
    r = c.execute("SELECT 脏 FROM 半截脏 WHERE 键=?", (_意图键,)).fetchone()
    return bool(r and r["脏"])


def 点验明细(c, 名键: str | None = None) -> list[dict[str, Any]]:
    """比对交：名键、悬空证有无、命中态、核对点。只交问题行（未收/撕证）。"""
    出 = []
    for r in 未收悬空账号(c, 名键):
        证 = r["悬空证号"]
        出.append({
            "名键": r["名键"],
            "账号": r["账号"],
            "命中态": r["命中态"],
            "悬空证": "无" if not 证 else ("有" if _证有效(r["名键"], 证) else "撕"),
            "核对点": "未收",
        })
    for r in 撕证账号(c, 名键):
        出.append({
            "名键": r["名键"],
            "账号": r["账号"],
            "命中态": r["命中态"],
            "悬空证": "无" if not r["悬空证号"] else "撕",
            "核对点": "撕证",
        })
    return 出


def 点验(c, 名键: str | None = None) -> dict[str, Any]:
    """点验：悬空键未收即红，错码「悬空键未收」；无证假活直接判错。"""
    明细 = 点验明细(c, 名键)
    return {
        "ok": not 明细,
        "错码": 错码未收 if 明细 else None,
        "悬空徽": 悬空徽(c),
        "明细": 明细,
    }


def _下一序(c, 名键: str) -> int:
    链 = _证链(名键)
    顶 = 0
    for r in c.execute(
        "SELECT 悬空证号 FROM 命中账 WHERE 名键=? AND 悬空证号 LIKE ?",
        (名键, f"{链}%"),
    ).fetchall():
        尾 = r["悬空证号"][len(链):]
        if 尾.isdigit():
            顶 = max(顶, int(尾))
    return 顶 + 1


def _立即开(c) -> bool:
    """失败闭：占不到写锁立刻让，不等锁。"""
    try:
        c.execute("BEGIN IMMEDIATE")
        return True
    except sqlite3.OperationalError:
        return False


def 收口(c, 名键: str) -> dict[str, Any]:
    """同键收口：钉证+改写命中态同一事务同成败；并发失败闭，败方空手。

    两阶段：意图（半截脏）先落盘，再开收口事务钉证；半截拉起走拉起清残。
    """
    c.execute("PRAGMA busy_timeout=0")
    if not _立即开(c):
        return {"ok": False, "错码": 错码冲突, "名键": 名键}
    try:
        c.execute("INSERT OR IGNORE INTO 半截脏(键,脏) VALUES(?,1)", (_意图键,))
        c.execute("UPDATE 半截脏 SET 脏=1 WHERE 键=?", (_意图键,))
        c.commit()  # 意图落盘（半截面）
    except sqlite3.Error:
        c.rollback()
        return {"ok": False, "错码": 错码失败, "名键": 名键}
    if not _立即开(c):
        return {"ok": False, "错码": 错码冲突, "名键": 名键}
    try:
        rows = 未收悬空账号(c, 名键)
        证: list[str] = []
        幂等 = False
        if rows:
            序 = _下一序(c, 名键)
            for r in rows:
                证号 = f"{_证链(名键)}{序:03d}"
                序 += 1
                n = c.execute(
                    "UPDATE 命中账 SET 命中态='废', 悬空证号=?"
                    " WHERE 账号=? AND 命中态='权威回填'",
                    (证号, r["账号"]),
                ).rowcount
                if n != 1:
                    raise sqlite3.IntegrityError(f"收口行被抢:{r['账号']}")
                证.append(证号)
        else:
            证 = [
                r["悬空证号"]
                for r in c.execute(
                    "SELECT 悬空证号 FROM 命中账"
                    " WHERE 名键=? AND 悬空证号 LIKE ? ORDER BY 悬空证号",
                    (名键, f"{_证链(名键)}%"),
                ).fetchall()
            ]
            幂等 = bool(证)
        c.execute("UPDATE 半截脏 SET 脏=0 WHERE 键=?", (_意图键,))
        c.commit()  # 收口提交：钉证与命中账改写同成败
        return {
            "ok": True,
            "名键": 名键,
            "证号": 证,
            "已收": 0 if 幂等 else len(证),
            "幂等": 幂等,
        }
    except sqlite3.Error:
        c.rollback()
        return {"ok": False, "错码": 错码失败, "名键": 名键}


def 拉起清残(c) -> dict[str, Any]:
    """半截收口拉起：只清残，不钉证、不冒充已收；余下悬空照实报。"""
    残 = 收口半截脏(c)
    if 残:
        c.execute("UPDATE 半截脏 SET 脏=0 WHERE 键=?", (_意图键,))
        c.commit()
    余 = 未收悬空账号(c)
    return {
        "ok": True,
        "清残": 残,
        "余悬空未收": len(余),
        "悬空徽": len({r["名键"] for r in 余}),
    }


def 样张(c, 名键: str) -> bytes:
    """切口样张：只认本主键过滤，悬收行按名键串联条号，字节级可对拍。"""
    rows = c.execute(
        "SELECT 账号,名键,命中态,悬空证号 FROM 命中账"
        " WHERE 名键=? AND 悬空证号 LIKE ? ORDER BY 悬空证号",
        (名键, f"{_证链(名键)}%"),
    ).fetchall()
    行 = ["账号|名键|命中态|悬空证号"]
    for r in rows:
        行.append("|".join([r["账号"], r["名键"], r["命中态"], r["悬空证号"]]))
    return ("\n".join(行) + "\n").encode("utf-8")
