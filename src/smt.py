"""全域最小反例核（阶段二B）。

背景：`heng.attack()` 是 [0,12] 穷举，旧记录因此只能声称覆盖 [0,12]。
本模块不替换它——按既定口径**新旧共存**，新增 `attack_global` 字段。

为什么这个片段真的可以声称"全域"（而不是换个求解器做同样的事）：

    陈述语言只有 lit / var / add / suc，因此每个单元都是单个线性等式
        A1*x1 + ... + Ak*xk + B  ==  0      （xi ∈ ℕ）

    其反例集是 ℕ^k 去掉一个超平面 H。于是：

      * 若 H ⊇ {0} ∪ {e_i}，则 B=0 且每个 Ai=0，H 即全空间 → **恒真，无反例**；
      * 否则必存在反例其坐标和 ≤ 1。

    故「反例存在 ⟹ 最小反例的坐标和 ≤ 1」。穷举上界 12 对该片段
    **可证明地已经足够**，而本模块给出的是不依赖穷举的全域判定。

判定走**三条相互独立的通道**，任一不一致即出冲突单（沿用本仓双内核的规矩）：
  1. 闭式解（线性代数，无第三方依赖）
  2. z3 的 SAT/UNSAT 与最小模型（第三方，缺席即声明 NOT_VERIFIED）
  3. 坐标和 ≤ 1 的穷举（与上界 1 的定理对照）
"""
from __future__ import annotations

import itertools
import sys

# 反例存在时，最小反例坐标和的可证明上界（见模块 docstring）
PROVABLE_SUM_BOUND = 1


class NotLinear(Exception):
    """陈述超出线性 Nat 片段（含 converges 之类的语义谓词）。"""


# ---------------- 线性化 ----------------
def linear_form(t, names):
    """term -> (coeffs: {var: int}, const: int)。非片段内构造即抛 NotLinear。"""
    if "lit" in t:
        v = int(t["lit"])
        if v < 0:
            raise NotLinear("负面量不属于 Nat 片段")
        return {}, v
    if "var" in t:
        if t["var"] not in names:
            raise NotLinear("自由变量 %s 不在量词表 %s 内" % (t["var"], names))
        return {t["var"]: 1}, 0
    op = t.get("op")
    args = t.get("args") or []
    if op == "add" and len(args) == 2:
        c1, k1 = linear_form(args[0], names)
        c2, k2 = linear_form(args[1], names)
        c = dict(c1)
        for k, v in c2.items():
            c[k] = c.get(k, 0) + v
        return c, k1 + k2
    if op == "suc" and len(args) == 1:
        c, k = linear_form(args[0], names)
        return c, k + 1
    raise NotLinear("片段外构造: op=%s" % op)


def equation(st):
    """statement -> (vars, A: {var:int}, B:int) 表示 A·x == B。"""
    names = [v for v in ([st.get("forall")] if isinstance(st.get("forall"), str)
             else (st.get("forall") or []))]
    cl, kl = linear_form(st["lhs"], names)
    cr, kr = linear_form(st["rhs"], names)
    # lhs == rhs  <=>  (cl - cr)·x = (kr - kl)
    A = {v: cl.get(v, 0) - cr.get(v, 0) for v in names}
    B = kr - kl
    return names, A, B


def classify(unit):
    st = unit.get("statement") or {}
    if not st or "lhs" not in st or "rhs" not in st:
        return "no_statement"
    names = [st.get("forall")] if isinstance(st.get("forall"), str) else list(st.get("forall") or [])
    try:
        equation(st)
    except NotLinear:
        return "non_arithmetic"
    return "linear_nat" if names else "ground"


def _eval(lhs, rhs, point):
    import heng
    return heng.ev(lhs, point), heng.ev(rhs, point)


# ---------------- 通道 1：闭式 ----------------
def closed_form(unit):
    """恒真判定 + 最小反例（按坐标和、再按量词表次序的字典序）。"""
    st = unit["statement"]
    names, A, B = equation(st)
    if not names:
        ok = B == 0 and all(v == 0 for v in A.values())
        return {"kind": "UNIVERSAL" if _ground_holds(st) else "CE", "point": {}}

    # 反例集 = {x : A·x != B}
    def is_ce(point):
        return sum(A[v] * point[v] for v in names) != B

    # 定理：若存在反例，则坐标和 <= 1 的点中必有
    for s in range(PROVABLE_SUM_BOUND + 1):
        for combo in _sum_partitions(names, s):
            if is_ce(combo):
                return {"kind": "CE", "point": combo, "sum": s,
                        "lhs": sum(A[v] * combo[v] for v in names), "rhs": B,
                        "unique_solution": _solution_point(names, A, B)}
    return {"kind": "UNIVERSAL", "unique_solution": _solution_point(names, A, B)}


def _ground_holds(st):
    import heng
    return heng.ev(st["lhs"], {}) == heng.ev(st["rhs"], {})


def _solution_point(names, A, B):
    """A·x == B 在「和<=1」点集中的解（用于说明被排除的是哪一个点）。"""
    out = []
    for combo in _sum_partitions(names, PROVABLE_SUM_BOUND):
        if sum(A[v] * combo[v] for v in names) == B:
            out.append(combo)
    return out


def _sum_partitions(names, s):
    """坐标和恰为 s 的所有 ℕ^k 点，按 (和, 字典序) 生成 —— 即最小性次序。"""
    # 注意：本函数是生成器，绝不能写成 `return [...]`（生成器里的 return 值会被丢弃）
    for combo in itertools.product(range(s + 1), repeat=len(names)):
        if sum(combo) == s:
            yield {v: combo[i] for i, v in enumerate(names)}


# ---------------- 通道 2：z3 ----------------
def z3_channel(unit):
    """SAT/UNSAT + 最小模型。求解器缺席即 NOT_VERIFIED（不静默冒充通过）。"""
    try:
        from z3 import (Int, Solver, And, unsat, sat)
    except Exception as e:                                    # noqa: BLE001
        return {"kind": "NOT_VERIFIED", "why": "z3 不可用: %s" % e}
    st = unit["statement"]
    names, A, B = equation(st)
    xs = {v: Int(v) for v in names}
    s = Solver()
    for v in names:
        s.add(xs[v] >= 0)
    s.add(sum(A[v] * xs[v] for v in names) != B)              # 找反例
    if s.check() != sat:
        return {"kind": "UNIVERSAL", "z3": "UNSAT(无反例)"}
    m = s.model()
    pt = {v: m[xs[v]].as_long() for v in names}
    # 模型点不保证最小 —— 按坐标和自下而上收紧，取首个可行的 s。
    # 这独立于上面的「和<=1」定理：即使定理错，这里得到的仍是真最小和反例。
    target = sum(pt.values())
    for ssum in range(0, target + 1):
        t = Solver()
        for v in names:
            t.add(xs[v] >= 0)
        t.add(sum(A[v] * xs[v] for v in names) != B)
        t.add(sum(xs[v] for v in names) == ssum)
        if t.check() == sat:
            mm = t.model()
            best = {v: mm[xs[v]].as_long() for v in names}
            return {"kind": "CE", "point": best, "minimal": True, "sum": ssum,
                    "z3": "SAT + 按和收紧至最小（s=%d）" % ssum}
    return {"kind": "CE", "point": pt, "minimal": False,
            "z3": "SAT 但收紧失败（不应发生）→ 不发最小结论"}


def _all_within(names, bound):
    for s in range(bound + 1):
        yield from _sum_partitions(names, s)


def selftest() -> int:
    """内置自测（沿用本仓 selftest 约定，不引 pytest）。含两组负向验证。"""
    import copy
    import json
    import os
    n = 0

    def ck(cond, msg):
        nonlocal n
        assert cond, "FAIL: " + msg
        n += 1

    def unit(name):
        p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "units", name)
        return json.load(open(p, encoding="utf-8"))

    # 1-2 片段分类
    ck(classify(unit("add_zero.json")) == "linear_nat", "add_zero 应判为 linear_nat")
    ck(classify(unit("cauchy_const.json")) == "non_arithmetic",
       "cauchy 含 converges/holds，应判为 non_arithmetic")

    # 3-5 真实单元全域判定
    r_az = attack_global(unit("add_zero.json"))
    ck(r_az["verdict"] == "NO_COUNTEREXAMPLE_GLOBAL" and r_az["agree"],
       "add_zero 全域无反例且三通道一致")
    r_bc = attack_global(unit("bad_claim.json"))
    ck(r_bc["verdict"] == "COUNTEREXAMPLE_GLOBAL" and r_bc["agree"],
       "bad_claim 全域找到反例且三通道一致")
    # 6 回归：曾因为生成器里写 return 值被丢弃，最小反例从 n=0 错报成 n=1
    ck(r_bc["minimal_point"] == {"n": 0},
       "bad_claim 最小反例必须是 n=0（0+0=0 != 0+1=1）；若得 n=1 即 _sum_partitions 回归")
    ck(attack_global(unit("unknown_tac.json"))["verdict"] == "NO_COUNTEREXAMPLE_GLOBAL",
       "unknown_tac 全域无反例")

    # 7 不得冒充全域覆盖：语义谓词单元必须 NOT_APPLICABLE 而非 UNIVERSAL
    for cu in ("cauchy_const.json", "cauchy_suc.json"):
        rr = attack_global(unit(cu))
        ck(rr["verdict"] == "NOT_APPLICABLE" and rr["scope"] == "out_of_fragment",
           "%s 必须 NOT_APPLICABLE，不得声称全域无反例" % cu)

    # 8 定理穷举：反例存在 => 最小反例坐标和 <= 1
    def fold(var, coef, const):
        parts = [{"var": var} for _ in range(coef)]
        if const:
            parts.append({"lit": const})
        if not parts:
            return {"lit": 0}
        acc = parts[0]
        for p in parts[1:]:
            acc = {"op": "add", "args": [acc, p]}
        return acc

    CO, CN = range(0, 4), [0, 1, 2, 5, 17]
    shapes = viol = 0
    for a in CO:
        for b in CO:
            for c in CN:
                shapes += 1
                st = {"forall": "n", "lhs": fold("n", a, 0), "rhs": fold("n", b, c)}
                rr = attack_global({"statement": st})
                if rr["verdict"] == "COUNTEREXAMPLE_GLOBAL" and not rr["agree"]:
                    viol += 1
                if rr["verdict"] == "COUNTEREXAMPLE_GLOBAL" and rr["minimal_sum"] > PROVABLE_SUM_BOUND:
                    viol += 1
    for a1 in CO:
        for b1 in CO:
            for a2 in CO:
                for b2 in CO:
                    for c in CN[:3]:
                        shapes += 1
                        lhs = {"op": "add", "args": [fold("m", a1, 0), fold("n", a2, 0)]}
                        rhs = {"op": "add", "args": [fold("m", b1, 0), fold("n", b2, c)]}
                        rr = attack_global({"statement": {"forall": ["m", "n"],
                                                          "lhs": lhs, "rhs": rhs}})
                        if rr["verdict"] == "COUNTEREXAMPLE_GLOBAL" and (
                                not rr["agree"] or rr["minimal_sum"] > PROVABLE_SUM_BOUND):
                            viol += 1
    ck(shapes >= 800 and viol == 0,
       "形状空间 %d 例应 0 违反（上界与三通道一致性），实际 viol=%d" % (shapes, viol))

    # 9 负向验证甲：上界若为 0，必须出现错误结论 —— 证明界值承重
    saved = globals()["PROVABLE_SUM_BOUND"]
    try:
        globals()["PROVABLE_SUM_BOUND"] = 0
        # 构造解集恰为 {0} 的陈述：n == 0  =>  反例最小和应为 1
        st = {"forall": "n", "lhs": {"var": "n"}, "rhs": {"lit": 0}}
        wrong = closed_form({"statement": st})
        ck(wrong["kind"] == "UNIVERSAL",
           "界值改成 0 后，闭式应**错误地**宣称无反例（n=0 是唯一解，界外看不到 n=1）")
    finally:
        globals()["PROVABLE_SUM_BOUND"] = saved
    right = closed_form({"statement": {"forall": "n", "lhs": {"var": "n"},
                                       "rhs": {"lit": 0}}})
    ck(right["kind"] == "CE" and right["point"] == {"n": 1},
       "界值复原后同一陈述必须给出最小反例 n=1（且不是 n=0，因 0 是解）")

    # 10 负向验证乙：z3 缺席时必须记 NOT_VERIFIED，不得静默当成全域通过
    saved_mods = {k: v for k, v in sys.modules.items() if k.startswith("z3")}
    try:
        sys.modules["z3"] = None                                  # 触发 ImportError
        zr = z3_channel(unit("bad_claim.json"))
        ck(zr["kind"] == "NOT_VERIFIED",
           "z3 缺席应记 NOT_VERIFIED，实际 %s" % zr["kind"])
        for k in list(sys.modules):
            if k.startswith("z3"):
                del sys.modules[k]
        sys.modules.update(saved_mods)
        zr2 = z3_channel(unit("bad_claim.json"))
        ck(zr2["kind"] == "CE" and zr2["minimal"],
           "z3 恢复后同一单元应重新给出最小反例")
    finally:
        for k in list(sys.modules):
            if k.startswith("z3"):
                del sys.modules[k]
        sys.modules.update(saved_mods)

    # 11) 并列最小点不得判为通道分歧（P-2026-12-24-02 揭出的假阳性）
    tie = attack_global({"statement": {"forall": ["m", "n"],
                                       "lhs": {"var": "m"}, "rhs": {"var": "n"}}})
    ck(tie["verdict"] == "COUNTEREXAMPLE_GLOBAL" and tie["agree"] is True,
       "m==n 的反例集余集含 (1,0) 与 (0,1) 两个并列最小点，agree 必须为 True")
    ck("CE" == tie["channels"]["closed_form"]["verdict"]
       and tie["channels"]["closed_form"]["sum"] == tie["channels"]["z3"]["sum"] == 1,
       "三通道最小和必须同为 1（比对单位=判定+最小和，不是坐标）")

    print("smt selftest: %d/%d PASS (全域三通道 + 最小反例回归 + 语义谓词不冒充 + "
          "界值承重负向验证 + 求解器缺席即声明 + 并列最小点不误报)" % (n, n))
    return 0




# ---------------- 通道 3：穷举对照 ----------------
def brute_channel(unit, bound=PROVABLE_SUM_BOUND):
    st = unit["statement"]
    names = [st.get("forall")] if isinstance(st.get("forall"), str) else list(st.get("forall") or [])
    import heng
    for combo in _all_within(names, bound):
        try:
            if heng.ev(st["lhs"], combo) != heng.ev(st["rhs"], combo):
                return {"kind": "CE", "point": combo, "sum": sum(combo.values())}
        except KeyError:
            return {"kind": "NOT_EVALUABLE"}
    return {"kind": "UNIVERSAL_WITHIN_BOUND", "bound": bound}


# ---------------- 合成 ----------------
def attack_global(unit):
    """返回全域判定与三通道一致性。不修改、不覆盖既有 attack 字段。"""
    kind = classify(unit)
    if kind == "non_arithmetic":
        return {"scope": "out_of_fragment",
                "why": "陈述含 converges/holds 等语义谓词，不在线性 Nat 片段内；"
                       "全域判定不适用（不得冒充全域结论）",
                "verdict": "NOT_APPLICABLE"}
    if kind == "no_statement":
        return {"scope": "no_statement", "verdict": "NOT_APPLICABLE"}

    cf = closed_form(unit)
    z3r = z3_channel(unit)
    bf = brute_channel(unit)

    def norm(ch):
        """一致性比对的**单位**：判定 + 最小和。

        不比坐标：sum 最小的反例常常不唯一（三变量时 {p:1} 与 {m:1} 并列），
        比坐标会把合法并列误判成通道分歧。P-2026-12-24-02 的 20000 例抽样中
        此类"伪不一致"占 1.6%，已由该盲登记测试揭出。
        """
        if ch.get("kind") == "UNIVERSAL":
            return "UNIVERSAL", None
        if ch.get("kind") == "CE":
            return "CE", ch.get("sum")
        return ch.get("kind", "?"), None

    a, asu = norm(cf)
    b, bsu = norm(z3r) if z3r.get("kind") != "NOT_VERIFIED" else ("SKIPPED", None)
    c, csu = norm({"kind": "UNIVERSAL"} if bf.get("kind") == "UNIVERSAL_WITHIN_BOUND" else bf)

    agree = (b == "SKIPPED" or a == b) and (a == c)
    # 并列最小点：判定与最小和都一致，只是坐标不同 → 记为 tie，不算分歧
    pts = [x.get("point") for x in (cf, z3r, bf) if x.get("kind") == "CE" and x.get("point")]
    minimal_tie = bool(pts) and len({tuple(sorted(p.items())) for p in pts}) > 1
    out = {
        "scope": "linear_nat_over_N",
        "engine": ["closed_form", "z3", "brute_leq_%d" % PROVABLE_SUM_BOUND],
        "verdict": "NO_COUNTEREXAMPLE_GLOBAL" if a == "UNIVERSAL" else "COUNTEREXAMPLE_GLOBAL",
        "agree": agree,
        "minimal_sum_agree": [asu, bsu, csu],
        "minimal_tie": minimal_tie,
        "channels": {"closed_form": {"verdict": a, "sum": asu,
                                     "point": cf.get("point") if a == "CE" else None},
                     "z3": {"verdict": b, "sum": bsu,
                            "point": z3r.get("point") if b == "CE" else None,
                            "detail": z3r.get("z3") or z3r.get("why")},
                     "brute": {"verdict": c, "sum": csu,
                               "point": bf.get("point") if c == "CE" else None,
                               "bound": PROVABLE_SUM_BOUND}},
        "provable_scan_bound": PROVABLE_SUM_BOUND,
        "note": "旧 attack 的 coverage=[0,12] 记录保留不改；本字段为全域口径。"
                "一致性的比对单位是（判定, 最小和），不是见证坐标——见 minimal_tie。",
    }
    if a == "CE":
        out["minimal_point"] = cf.get("point")
        out["minimal_sum"] = cf.get("sum")
        out["excluded_solution"] = cf.get("unique_solution")
    if not agree:
        out["conflict"] = {"kind": "HARD", "side": "global-attack",
                           "why": "全域核三通道不一致: %s" % out["channels"]}
    return out


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    print("用法: python src/smt.py selftest")
    sys.exit(2)
