# heng — 「衡」研究编译器（阶段一完成 + 阶段二A 落地）

设计权威文本：`YIMENGLAOSHI/evidence-schema` → **docs/45-heng-language-v0.1.md**（含评审注记）。
本仓是其可运行实现，**仍不是完整语言**。

## 现在能跑什么

```bash
python src/heng.py selftest          # 11/11 PASS
python src/blind.py selftest         # 10/10 PASS
python src/heng.py run units/add_zero.json units/bad_claim.json units/unknown_tac.json
```

后端为**真实内核**：Lean 4.37.1（纯 core，无 mathlib）+ **Agda 2.9.0**（已装，真类型检查）。

## 五个单元的实测状态

| 单元 | status | dual_style | lean | agda | attack |
|---|---|---|---|---|---|
| `add_zero` | `VERIFIED_DUAL_KERNEL` | **True** | rc=0 | CHECKED_PASS | 未找到，覆盖 [0,12] |
| `bad_claim` | `REFUTED` | True | rc=1 | CHECKED_FAIL rc=42 | **反例 n=0**（0≠1） |
| `unknown_tac` | `ACCEPTED_BOTH_KERNELS` | False | rc=0 | CHECKED_PASS | 未找到，覆盖 [0,12] |
| `cauchy_const` | `VERIFIED_DUAL_KERNEL` | False | rc=0 | CHECKED_PASS | `n/a-backend-src` |
| `cauchy_suc` | `VERIFIED_DUAL_KERNEL` | False | rc=0 | CHECKED_PASS | `n/a-backend-src` |

字段语义（易误读，写清）：

- **`dual_style`** = 战术风格与证明项风格经规范化后**指纹是否一致**，与"双内核"无关。
- **`VERIFIED_DUAL_KERNEL`** 的成立条件是 *两端内核 rc=0* 且（*风格指纹一致* 或 *该单元自带后端源码 `impl`*）。
  Cauchy 两项是 `impl` 试点，故 `dual_style=False` 仍为双内核通过——**不是矛盾，是走了 `impl` 分支**。
- **`ACCEPTED_BOTH_KERNELS`** = 两端都接受但风格未收敛且无 `impl`（`unknown_tac` 即此）。
- `bad_claim` 的 `agda rc=42`、`lean rc=1` 是**如实记录的拒绝**，不是工具故障。

## 与 §4 架构的对应与缺口（诚实清单）

| 架构件 | 状态 |
|---|---|
| 研究单元格式 | ✅ `research-unit/v0`（JSON 形状先行；表面语法冻结前不造解析器——§10-R2 的自我约束） |
| 规范化器+指纹 | ✅ 受限核心（Nat/add/induction/cong/refl） |
| Lean 后端 | ✅ 真实编译（4.37.1） |
| Agda 后端 | ✅ **真实类型检查**（Agda 2.9.0；`units/evidence/*.agdai` 为凭） |
| attack | ⚠️ **仅 [0,12] 穷举**，找不到即 `{"found": false, "coverage": [0,12]}` |
| shrink | ⚠️ 仅 REFUTED 路径产出（`bad_claim`: `minimal_within_coverage=0` + 明示"全域最小属阶段二 SMT 核"）；其余单元为 `null`（无反例可收窄，非漏实现） |
| boundary | ⚠️ 同上，`bad_claim` 产出 `NARROW_CANDIDATE` 收窄候选；其余 `null` |
| 盲登记 | ✅ **阶段二A 已实现**（`src/blind.py`：commit/reveal/seal + 哈希链，10/10） |
| 双内核证明 | ✅ **可达**（原"不可达声明"已随 Agda 安装而失效） |

## 天花板仍钉在 `machine_checked`

五份证据记录的 `evidence` 均为 `{"method": …, "source": "local_self", "ceiling": "machine_checked"}`。
**`source=local_self` 是原因**：本仓自证，无外部收讫，因此按自家阶梯纪律**不可能**升到
`externally_validated`。这不是实现缺失，而是本语言对自己生效的约束——也是"盲登记接真实裁决窗口"
（seal 锚到真实外部事件）要解决的那一半问题。

## attack 覆盖 [0,12] 是当前的真边界

`attack(unit, lo=0, hi=12)` 是区间穷举。扩到全域需要 SMT 核，但有个**先决问题**：
受限核心含 `induction` 模式匹配，**不是纯 QF_LIA**，接求解器前须先判定哪一片可真判定，
否则"全域"是假声明。既有 [0,12] 记录**保留不改**，扩核时新增覆盖字段并置共存
（新旧口径可对比，不抹历史）。

## 价值判据（§11）

不替代 Lean/Agda；不自动产生定理；AI 只生成候选。判据是**能否让错误更容易被发现**——
`bad_claim` 的 REFUTED 行（带反例与复现命令）与 `unknown_tac` 的显式拒绝行，
仍是这条判据目前最小的正面证据。
