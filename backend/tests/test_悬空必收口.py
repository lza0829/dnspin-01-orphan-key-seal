"""悬空必收口：预置悬空（账挂权威回填、正格无同键活行）→ 收口钉证转绿。

只咬悬空键收口；证走命中账行内钉（悬收前缀、按名键串联条号）。
"""
from app.db import 预置目录
from app.modules import 析钉栈, 悬空键收口
from conftest import 读预置, 落预置

主键 = "orphan.seal"
邻键 = "orphan.peer"


def test_预置悬空点验红(库):
    落预置(库, 读预置("orphan_seal_ok"))
    # 预置：命中账有权威回填行、正格无同键活行 → 徽起，点验红
    assert 悬空键收口.悬空徽(库) == 2  # 主键 + 邻键
    验 = 悬空键收口.点验(库, 主键)
    assert not 验["ok"]
    assert 验["错码"] == "悬空键未收"
    assert {r["账号"] for r in 验["明细"]} == {"账-悬-1", "账-悬-2"}
    assert all(r["核对点"] == "未收" and r["悬空证"] == "无" for r in 验["明细"])


def test_寿期扫旁听不得冒充已收口(库):
    # 专用键（与正常回填键拆开）：活格 + 权威回填账，将过期
    库.execute(
        "INSERT INTO 正缓存格(格号,名键,应答摘要,TTL秒,入时,态) VALUES(?,?,?,?,?,?)",
        ("正-扫-1", "sweep.orphan", "dig", 1, 1.0, "活"),
    )
    库.execute(
        "INSERT INTO 命中账(账号,问号,名键,命中态,时) VALUES(?,?,?,?,?)",
        ("账-扫-1", "问-扫-1", "sweep.orphan", "权威回填", 2.0),
    )
    库.commit()
    assert 悬空键收口.点验(库, "sweep.orphan")["ok"]  # 活格在，非悬空
    析钉栈.扫废到期(库, 现在=999999)  # 寿期扫旁听：格废成悬空
    assert 库.execute("SELECT COUNT(*) FROM 寿期扫").fetchone()[0] >= 1  # 旁听菜单在场
    验 = 悬空键收口.点验(库, "sweep.orphan")
    assert not 验["ok"] and 验["错码"] == "悬空键未收"  # 旁听不得顶替主证水位
    assert 悬空键收口.悬空徽(库) == 1
    r = 悬空键收口.收口(库, "sweep.orphan")
    assert r["ok"] and r["证号"] == ["悬收-sweep.orphan-001"]
    assert 悬空键收口.点验(库, "sweep.orphan")["ok"]
    assert 悬空键收口.悬空徽(库) == 0  # 收口后悬空徽须灭


def test_收口钉证可翻命中态收废(库):
    落预置(库, 读预置("orphan_seal_ok"))
    r = 悬空键收口.收口(库, 主键)
    assert r["ok"] and not r["幂等"]
    assert r["证号"] == ["悬收-orphan.seal-001", "悬收-orphan.seal-002"]
    assert r["已收"] == 2
    # 证（名键、账号、证号）必须能翻到，命中态收到废
    rows = 库.execute(
        "SELECT 账号,名键,命中态,悬空证号 FROM 命中账"
        " WHERE 悬空证号 LIKE '悬收-orphan.seal-%' ORDER BY 悬空证号"
    ).fetchall()
    assert [r["账号"] for r in rows] == ["账-悬-1", "账-悬-2"]
    assert all(r["名键"] == 主键 and r["命中态"] == "废" for r in rows)
    # 钉证与命中态同成败：不存在「有证未废」或「废而无证」的行
    裂 = 库.execute(
        "SELECT COUNT(*) FROM 命中账 WHERE (悬空证号 IS NULL) <> (命中态 NOT IN ('废','改挂'))"
    ).fetchone()[0]
    assert 裂 == 0
    assert 悬空键收口.点验(库, 主键)["ok"]


def test_邻票禁止串用本键(库):
    落预置(库, 读预置("orphan_seal_ok"))
    悬空键收口.收口(库, 主键)
    # 邻键账号不得被本键收口带走
    邻 = 库.execute(
        "SELECT 命中态,悬空证号 FROM 命中账 WHERE 名键=?", (邻键,)
    ).fetchone()
    assert 邻["命中态"] == "权威回填" and 邻["悬空证号"] is None
    assert not 悬空键收口.点验(库, 邻键)["ok"]  # 邻键仍悬空红
    assert 悬空键收口.悬空徽(库) == 1  # 主键徽灭，邻键徽仍亮
    # 本键样张只认本主键，邻票行不入
    assert 邻键.encode() not in 悬空键收口.样张(库, 主键)


def test_正缓存格旁听未动(库):
    落预置(库, 读预置("orphan_seal_ok"))
    前 = [dict(r) for r in 库.execute("SELECT * FROM 正缓存格 ORDER BY 格号").fetchall()]
    悬空键收口.收口(库, 主键)
    后 = [dict(r) for r in 库.execute("SELECT * FROM 正缓存格 ORDER BY 格号").fetchall()]
    assert 前 == 后  # 命中账主改，正缓存格只旁听


def test_样张字节级对拍(库):
    落预置(库, 读预置("orphan_seal_ok"))
    悬空键收口.收口(库, 主键)
    期望 = (预置目录 / "orphan_seal_ok" / "样张.txt").read_bytes()
    assert 悬空键收口.样张(库, 主键) == 期望


def test_连点两次幂等不得冒充双线程(库):
    落预置(库, 读预置("orphan_seal_ok"))
    r1 = 悬空键收口.收口(库, 主键)
    样1 = 悬空键收口.样张(库, 主键)
    r2 = 悬空键收口.收口(库, 主键)
    assert r1["ok"] and r2["ok"]
    assert r2["幂等"] and r2["已收"] == 0
    assert r2.get("错码") != 悬空键收口.错码冲突  # 连点≠双线程
    assert r2["证号"] == r1["证号"]  # 回放同一套证
    assert 悬空键收口.样张(库, 主键) == 样1  # 不得多钉


def test_析情屏命中账正格同批刷新且徽与核证同源(库):
    落预置(库, 读预置("orphan_seal_ok"))
    # 同源：析情屏概况徽 == 析核对徽 == 核证函数徽，禁止本地加减
    assert 析钉栈.情概况(库)["悬空徽"] == 悬空键收口.悬空徽(库) == 2
    k = 析钉栈.析核对(库)
    assert k["悬空徽"] == 2 and k["核对位"] == "未齐" and k["错码"] == "悬空键未收"
    悬空键收口.收口(库, 主键)
    悬空键收口.收口(库, 邻键)
    # 同批刷新：三视图同见收口后状态，悬空徽须灭
    assert 析钉栈.情概况(库)["悬空徽"] == 0
    k2 = 析钉栈.析核对(库)
    assert k2["核对位"] == "通过" and k2["悬空徽"] == 0 and k2["错码"] is None
    账 = 库.execute("SELECT COUNT(*) FROM 命中账 WHERE 命中态='废'").fetchone()[0]
    assert 账 == 3
    活 = 库.execute("SELECT COUNT(*) FROM 正缓存格 WHERE 态='活'").fetchone()[0]
    assert 活 == 1  # 正-常-活 未动
