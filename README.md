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
| attack | ⚠️ **仅 [0,12] 穷举**，找不到即 `{"found": false, "coverage": [0,12]}`（按口径原样保留） |
| attack_global | ✅ 全域三通道核（`src/smt.py`，13/13）；语义谓词单元如实 `NOT_APPLICABLE` |
| shrink | ⚠️ 仅 REFUTED 路径产出（`bad_claim`: `minimal_within_coverage=0` + 明示"全域最小属阶段二 SMT 核"）；其余单元为 `null`（无反例可收窄，非漏实现） |
| boundary | ⚠️ 同上，`bad_claim` 产出 `NARROW_CANDIDATE` 收窄候选；其余 `null` |
| 盲登记 | ✅ **阶段二A 已实现**（`src/blind.py`：commit/reveal/seal + 哈希链，10/10） |
| 双内核证明 | ✅ **可达**（原"不可达声明"已随 Agda 安装而失效） |

## 天花板仍钉在 `machine_checked`

五份证据记录的 `evidence` 均为 `{"method": …, "source": "local_self", "ceiling": "machine_checked"}`。
**`source=local_self` 是原因**：本仓自证，无外部收讫，因此按自家阶梯纪律**不可能**升到
`externally_validated`。这不是实现缺失，而是本语言对自己生效的约束——也是"盲登记接真实裁决窗口"
（seal 锚到真实外部事件）要解决的那一半问题。

## 全域最小反例核（阶段二B，已落地）

`src/smt.py`。**旧 `attack` 字段与 [0,12] 记录一律保留不改**，新增 `attack_global` 并存，两口径可比对。

本模块不是"把穷举换成 z3"。关键在陈述语言的形状：只有 `lit / var / add / suc`，
故每个算术单元都是一个线性等式 `A·x == B`（`x ∈ ℕ^k`），其反例集是 ℕ^k 去掉一个超平面。
于是可证：

> 若反例存在，则**坐标和 ≤ 1** 的点中必有反例。
> （若超平面包含原点与全部单位向量 e_i，则 B=0 且每个 A_i=0 → 恒真 → 无反例。）

所以 `PROVABLE_SUM_BOUND = 1`。原 `hi=12` 对该片段**可证明地已经足够**，
穷举的盲区在这个片段上是空的——真正的增益是**全域结论不再依赖穷举**。

判定走**三条相互独立的通道**，任一不一致即出 HARD 冲突单（沿用本仓双内核规矩）：
闭式线性代数（无第三方依赖）、z3 SAT/UNSAT + 按和收紧到最小、坐标和 ≤ 1 的穷举对照。

```bash
python src/smt.py selftest     # 13/13 PASS
```

实测（`python src/heng.py selftest` 重新生成 5 份证据后）：

| 单元 | attack（旧，保留） | attack_global（新） | 三通道 |
|---|---|---|---|
| `add_zero` | 未找到，覆盖 [0,12] | **`NO_COUNTEREXAMPLE_GLOBAL`** | agree |
| `bad_claim` | 反例 n=0，覆盖 [0,12] | **`COUNTEREXAMPLE_GLOBAL`**，最小 n=0 | agree |
| `unknown_tac` | 未找到，覆盖 [0,12] | **`NO_COUNTEREXAMPLE_GLOBAL`** | agree |
| `cauchy_const` | `n/a-backend-src` | **`NOT_APPLICABLE`** | — |
| `cauchy_suc` | `n/a-backend-src` | **`NOT_APPLICABLE`** | — |

**Cauchy 两项必须 `NOT_APPLICABLE`**：它们的 op 是 `converges / holds / suc_comp / const_seq`，
是序列收敛语义谓词，**不在算术语句片段内**。全域核对它们不适用——
把它们写成"全域无反例"就是本语言要防的那种冒充。

### 一处更正

本节此前写的是"核心含 `induction` 模式匹配，**不是纯 QF_LIA**，接求解器前须先判定"。
**这句错了**：`induction` 只在**证明**语言里，`attack` 只看**陈述**语言，
而陈述语言实测就是线性 Nat（三个算术单元 `ops=['add']`、单变量）。
正确结论是"该片段可判定，且最小反例上界可证为 1"。

### 仍未闭合

`heng-evidence.schema.json` 的 `additionalProperties` 缺省为**宽松**，
所以 `attack_global` 一度**通过校验却完全不受约束**。已在 evidence-schema **PR #70**
补上真约束：结构层 `if/then` 要求 CE 声称必带见证，语义层 **R6** 禁止
"三通道不一致还称全域无反例"、"旧核有反例而全域核称无"、"片段外记 agree=true"、
"z3 缺席不留原因"。selftest 判例 9 → 17（4 正 13 负），并做了**变异测试**
（删 R6 或删 if/then，selftest 必须挂）证明这两层都是承重的。
本仓 5 份证据文件对新 schema 实测 5/5 PASS。

## 价值判据（§11）

不替代 Lean/Agda；不自动产生定理；AI 只生成候选。判据是**能否让错误更容易被发现**——
`bad_claim` 的 REFUTED 行（带反例与复现命令）与 `unknown_tac` 的显式拒绝行，
仍是这条判据目前最小的正面证据。
