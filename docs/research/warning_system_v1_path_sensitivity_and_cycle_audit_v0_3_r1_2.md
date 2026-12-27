# V0.3-R1.1 有限阈值扰动与周期簇审计

## 审计范围
- 成熟事件×观察窗口：323条；未成熟记录排除。
- 固定事件入口、锚点日期和事实层，仅对解释阈值做单因素扰动（OFAT）。
- 这属于规则敏感性与描述性周期簇审查，不是独立预测验证，不产生条件概率。

## R1.1基线标签分布
- B_CONTINUED_DOWNTREND: 39（12.1%）
- T_PULLBACK_CONTINUATION: 36（11.1%）
- T_BEAR_TRANSITION: 33（10.2%）
- B_REVERSAL: 33（10.2%）
- T_UNRESOLVED: 30（9.3%）
- B_UNRESOLVED: 26（8.0%）
- T_VOLATILE_REPAIR: 24（7.4%）
- T_RISK_FADE_CONTINUATION: 23（7.1%）
- B_BASE_BUILD: 20（6.2%）
- T_UPTREND_CONTINUATION: 20（6.2%）
- B_REBOUND: 18（5.6%）
- B_VOLATILE_RECOVERY: 12（3.7%）
- T_HIGH_RANGE: 9（2.8%）

## 阈值扰动结果
| 参数 | 扰动 | 标签变化 | 变化率 | 未决数 | 未决率 | 从未决转出 | 新增未决 |
|---|---:|---:|---:|---:|---:|---:|---:|
| end_confirm | -2 | 21/323 | 6.5% | 42 | 13% | 14 | 0 |
| end_confirm | 2 | 20/323 | 6.2% | 68 | 21.1% | 1 | 13 |
| terminal_floor | -1 | 0/323 | 0% | 56 | 17.3% | 0 | 0 |
| terminal_floor | 1 | 89/323 | 27.6% | 114 | 35.3% | 0 | 58 |
| terminal_soft_cap | -1 | 0/323 | 0% | 56 | 17.3% | 0 | 0 |
| terminal_soft_cap | 1 | 0/323 | 0% | 56 | 17.3% | 0 | 0 |
| above_share | -0.05 | 13/323 | 4% | 47 | 14.6% | 9 | 0 |
| above_share | 0.05 | 34/323 | 10.5% | 73 | 22.6% | 0 | 17 |
| below_share | -0.05 | 0/323 | 0% | 56 | 17.3% | 0 | 0 |
| below_share | 0.05 | 1/323 | 0.3% | 57 | 17.6% | 0 | 1 |
| excursion | -3 | 31/323 | 9.6% | 45 | 13.9% | 11 | 0 |
| excursion | 3 | 17/323 | 5.3% | 64 | 19.8% | 0 | 8 |
| bounded_range | -2 | 5/323 | 1.5% | 58 | 18% | 0 | 2 |
| bounded_range | 2 | 0/323 | 0% | 56 | 17.3% | 0 | 0 |
| neutral_band | -1 | 3/323 | 0.9% | 58 | 18% | 0 | 2 |
| neutral_band | 1 | 3/323 | 0.9% | 54 | 16.7% | 2 | 0 |

## 周期簇分布
| 周期簇 | 独立事件数 | 成熟事件×窗口 | 底部窗口 | 顶部窗口 | 标签构成 |
|---|---:|---:|---:|---:|---|
| Z25_00 | 16 | 48 | 39 | 9 | T_VOLATILE_REPAIR:1; T_BEAR_TRANSITION:5; B_UNRESOLVED:9; B_CONTINUED_DOWNTREND:7; B_REVERSAL:10; B_REBOUND:4; B_VOLATILE_RECOVERY:4; B_BASE_BUILD:5; T_UNRESOLVED:2; T_RISK_FADE_CONTINUATION:1 |
| Z25_01 | 20 | 60 | 9 | 51 | B_REVERSAL:3; T_UPTREND_CONTINUATION:11; T_PULLBACK_CONTINUATION:15; T_HIGH_RANGE:1; T_RISK_FADE_CONTINUATION:12; T_VOLATILE_REPAIR:7; T_UNRESOLVED:5; B_CONTINUED_DOWNTREND:4; B_VOLATILE_RECOVERY:2 |
| Z25_02 | 19 | 57 | 42 | 15 | T_UPTREND_CONTINUATION:1; T_VOLATILE_REPAIR:2; T_UNRESOLVED:3; T_BEAR_TRANSITION:6; B_CONTINUED_DOWNTREND:13; B_VOLATILE_RECOVERY:3; B_BASE_BUILD:10; B_UNRESOLVED:7; B_REVERSAL:5; B_REBOUND:4; T_HIGH_RANGE:3 |
| Z25_03 | 27 | 81 | 18 | 63 | T_VOLATILE_REPAIR:9; T_RISK_FADE_CONTINUATION:5; T_BEAR_TRANSITION:16; B_REVERSAL:9; T_UPTREND_CONTINUATION:6; T_PULLBACK_CONTINUATION:11; T_UNRESOLVED:13; T_HIGH_RANGE:3; B_REBOUND:3; B_CONTINUED_DOWNTREND:2; B_VOLATILE_RECOVERY:1; B_UNRESOLVED:3 |
| Z25_04 | 15 | 45 | 39 | 6 | T_BEAR_TRANSITION:4; B_CONTINUED_DOWNTREND:12; B_BASE_BUILD:5; B_UNRESOLVED:7; B_REVERSAL:6; B_REBOUND:7; T_HIGH_RANGE:1; T_RISK_FADE_CONTINUATION:1; B_VOLATILE_RECOVERY:2 |
| Z25_05 | 12 | 32 | 1 | 31 | T_UNRESOLVED:7; T_PULLBACK_CONTINUATION:10; T_RISK_FADE_CONTINUATION:4; T_HIGH_RANGE:1; T_VOLATILE_REPAIR:5; T_UPTREND_CONTINUATION:2; T_BEAR_TRANSITION:2; B_CONTINUED_DOWNTREND:1 |

## 结论与限制
- 事件的13/26/52周结果彼此相关；周期簇内多个事件也高度相关，记录数不能当作独立样本数。
- 周期簇是回顾性分组，不等同于严格独立牛熊周期真值；首尾簇可能不完整。
- 阈值扰动出现标签翻转，代表解释结果对规则边界敏感；频数较高不代表标签稳健。
- 本轮尚未完成完整周期逐簇留出复核与人工逐例错例审计，也未进行实时因果预警回放。
- **冻结判断：R1.1暂不冻结为正式路径标签标准，保留为候选基线；不发布条件概率、不启动实时预警。**
