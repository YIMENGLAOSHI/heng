# heng — 「衡」研究编译器（v0.1 实现起点）

设计权威文本：`YIMENGLAOSHI/evidence-schema` → **docs/45-heng-language-v0.1.md**（含评审注记）。
本仓是其**阶段一第一块地基**的可运行实现，不是完整语言。

## 现在能跑什么（阶段一受限核心）

```bash
python src/heng.py selftest
python src/heng.py run units/add_zero.json units/bad_claim.json units/unknown_tactic.json
```

| 单元 | 演示 | 实测状态 |
|---|---|---|
| `add_zero` | 双风格（战术/证明项）规范化为同一核心证明 → 指纹一致 → Lean 真实编译通过 | `VERIFIED_FORMAL_LOCAL`（dual=True, lean rc=0） |
| `bad_claim` | 假命题 n+0=n+1：attack 找到最小反例 n=0，Lean 内核拒绝（rc=1 如实记录） | `REFUTED`（带复现信息） |
| `unknown_tactic` | 冻结子集外的 `omega`：显式拒绝 → SOFT 冲突单，**不静默通过** | `PROVEN_SINGLE_STYLE`（dual=False） |

自检 7/7。证据记录（`units/evidence/*.evidence.json`）含：语句/证明指纹、两风格一致性、
Lean 版本+退出码、Agda 状态、attack 覆盖范围、两维证据（方法×来源）、天花板
`machine_checked`、R4 逐字常量。

## 与 §4 架构的对应与缺口（诚实清单）

| 架构件 | 状态 |
|---|---|
| 研究单元格式 | ✅ `research-unit/v0`（JSON 形状先行；表面语法冻结前不造解析器——§10-R2 风险条目的自我约束） |
| 规范化器+指纹 | ✅ 受限核心（Nat/add/induction/cong/refl） |
| Lean 后端 | ✅ 真实编译（本机 Lean 4.37.1，纯 core，无 mathlib） |
| Agda 后端 | ⚠️ 文件生成 ✅，类型检查 **NOT_VERIFIED**（本机未装 Agda——缺席即声明） |
| attack/shrink/boundary | attack ✅（受限求值器）；shrink/boundary 未实现（阶段二） |
| 盲登记/语义锚定强制 | 未实现（阶段二；meaning 块已在单元格式中占位） |
| 双内核证明（dual_kernel） | **不可达声明**：Agda 检查缺席时证据方法维最高 `formal_proof(single-kernel)`——这正是本语言自己的阶梯纪律对自己的约束 |

## 边界

不替代 Lean/Agda；不自动产生定理；AI 只生成候选。价值判据按 §11：**能否让错误更容易被发现**——`bad_claim` 的 REFUTED 行与 `unknown_tactic` 的拒绝行，就是这条判据目前最小的正面证据。
