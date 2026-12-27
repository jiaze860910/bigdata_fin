# R1.3修复事实表：证据重建与周期簇审计

## 1. 范围与口径
- 输入仅使用修复后的事实表 `path_facts_v0_3_schema_repaired_r1_3.csv` 与修复后主路径标签 `path_interpretations_v0_3_r1_3.csv`；旧R1.1证据等级和证据文本全部弃用。
- 323条成熟事件×窗口记录；10条未成熟窗口不生成证据等级。
- 证据重建是规则可解释性审计，不是预测准确率或概率校准。
- 支持证据按主路径定义逐项重建；反向证据记录可能与主路径相冲突的事实；冲突标记按反向证据数量及支持/反向并存生成。
- 证据等级仅反映规则条件满足程度：STRONG（≥4项支持且无反向）、MODERATE（≥3项支持且≤1项反向）、WEAK（≥2项支持且≤2项反向）、否则INSUFFICIENT。UNRESOLVED一律INSUFFICIENT。此等级不是置信概率。

## 2. 重建后的证据等级
- WEAK: 22 (6.8%)
- STRONG: 159 (49.2%)
- INSUFFICIENT: 80 (24.8%)
- MODERATE: 62 (19.2%)
- 证据冲突记录：7/323。
- 主路径未决记录：71/323。
- 注意：此处等级规则为新审计口径，不能与旧R1.1等级直接比较；支持证据条目数也不等于独立信息量。

## 3. 28条旧新标签差异复核
- 旧标签与修复后重放差异共28条，涉及24个事件。
- 其中18条由旧确定标签转为修复后未决；3条由旧未决转为修复后确定标签；其余为确定类别之间的变化。
- 主要差异模式：旧标签中持续下跌/熊市转换、反转/反弹、顶部延续/未决边界受末端字段错位影响；修复后必须接受新的主路径标签，不能保留旧证据等级。
- 重点案例：B_2015-06-22的52周标签由旧持续下跌转为修复后未决。事实显示期末仍偏弱，但末端收益/占比与中途大幅反弹构成多阶段路径，单一终态标签证据不足；保留未决比强行归类稳妥。

## 4. 周期簇稳定性与相关性
Z25_00: 48条窗口记录 / 16个事件；未决15 (31.3%)；证据等级 {"WEAK":5,"STRONG":17,"INSUFFICIENT":15,"MODERATE":11}；主路径 {"T_VOLATILE_REPAIR":1,"T_BEAR_TRANSITION":3,"T_UNRESOLVED":4,"B_UNRESOLVED":11,"B_CONTINUED_DOWNTREND":5,"B_REVERSAL":10,"B_REBOUND":4,"B_VOLATILE_RECOVERY":4,"B_BASE_BUILD":5,"T_RISK_FADE_CONTINUATION":1}；旧新差异4条
Z25_01: 60条窗口记录 / 20个事件；未决13 (21.7%)；证据等级 {"STRONG":35,"INSUFFICIENT":14,"MODERATE":9,"WEAK":2}；主路径 {"B_REVERSAL":2,"B_REBOUND":2,"T_UPTREND_CONTINUATION":10,"T_PULLBACK_CONTINUATION":15,"T_HIGH_RANGE":1,"T_RISK_FADE_CONTINUATION":6,"T_VOLATILE_REPAIR":7,"T_UNRESOLVED":12,"B_CONTINUED_DOWNTREND":2,"B_VOLATILE_RECOVERY":2,"B_UNRESOLVED":1}；旧新差异10条
Z25_02: 57条窗口记录 / 19个事件；未决11 (19.3%)；证据等级 {"STRONG":23,"MODERATE":19,"INSUFFICIENT":13,"WEAK":2}；主路径 {"T_UPTREND_CONTINUATION":1,"T_VOLATILE_REPAIR":2,"T_UNRESOLVED":4,"T_BEAR_TRANSITION":5,"B_CONTINUED_DOWNTREND":13,"B_VOLATILE_RECOVERY":3,"B_BASE_BUILD":10,"B_UNRESOLVED":7,"B_REBOUND":4,"T_HIGH_RANGE":3,"B_REVERSAL":5}；旧新差异3条
Z25_03: 81条窗口记录 / 27个事件；未决18 (22.2%)；证据等级 {"WEAK":6,"STRONG":44,"MODERATE":12,"INSUFFICIENT":19}；主路径 {"T_VOLATILE_REPAIR":9,"T_RISK_FADE_CONTINUATION":5,"T_BEAR_TRANSITION":15,"B_REVERSAL":8,"T_UPTREND_CONTINUATION":6,"T_PULLBACK_CONTINUATION":11,"T_UNRESOLVED":14,"T_HIGH_RANGE":3,"B_REBOUND":4,"B_CONTINUED_DOWNTREND":1,"B_VOLATILE_RECOVERY":1,"B_UNRESOLVED":4}；旧新差异5条
Z25_04: 45条窗口记录 / 15个事件；未决7 (15.6%)；证据等级 {"STRONG":23,"MODERATE":7,"INSUFFICIENT":12,"WEAK":3}；主路径 {"T_BEAR_TRANSITION":4,"B_CONTINUED_DOWNTREND":12,"B_BASE_BUILD":5,"B_UNRESOLVED":7,"B_REVERSAL":6,"B_REBOUND":7,"T_HIGH_RANGE":1,"T_RISK_FADE_CONTINUATION":1,"B_VOLATILE_RECOVERY":2}；旧新差异2条
Z25_05: 32条窗口记录 / 12个事件；未决7 (21.9%)；证据等级 {"STRONG":17,"INSUFFICIENT":7,"MODERATE":4,"WEAK":4}；主路径 {"T_UPTREND_CONTINUATION":3,"T_PULLBACK_CONTINUATION":8,"T_RISK_FADE_CONTINUATION":5,"T_UNRESOLVED":7,"T_HIGH_RANGE":1,"T_VOLATILE_REPAIR":5,"T_BEAR_TRANSITION":2,"B_CONTINUED_DOWNTREND":1}；旧新差异4条
- 共6个回顾性周期簇；其中4个完整簇、1个初始边界簇、1个最新未完成簇。簇内事件并非独立，13/26/52周窗口重复观察也非独立。
- 28条旧新差异分布在多个周期簇，不能归因于单一簇；但周期簇数仅4个完整簇，无法形成稳健的样本外统计验证。
- 同一簇内多事件可能来自同一轮行情阶段，事件重叠与窗口交叠会放大样本量表象。

## 5. 阈值敏感性解释
- 修复后单因素扰动中，变化率较高的是meaningful_excursion：阈值放宽3个百分点影响30/323（9.3%），收紧3个百分点影响18/323（5.6%）。这表明“显著途中波动/深回撤”与“普通回调/波动修复/高位区间”边界仍敏感。
- end_confirmation上下调整2个百分点分别影响17/323（5.3%）和19/323（5.9%），且收紧时未决率升至24.8%。
- terminal_return_floor、锚点上下方占比、区间阈值和中性末端带的小幅扰动总体影响较小（大多≤1.5%）。
- 因此，路径规则不是所有边界都稳定；尤其途中波动阈值和期末确认门槛仍需进一步做预先登记的有限复核，不应通过反复调参追求低未决率。

## 6. 结论与决策
- **证据层完成重建，但R1.3路径解释层仍不具备冻结条件。**
- 原因：①28条旧新标签差异确认旧证据污染；②核心途中波动阈值存在5.6%-9.3%的标签敏感性；③只有4个完整周期簇，簇内高度相关；④候选事件入口本身仍是回顾性回撤/涨幅锚点，尚未证明对实时预警入口稳健。
- **不发布历史路径条件概率，不启动实时预警引擎。**
- 旧正式系统及旧仪表盘保持原状；本轮只更新warning-system-v1分支。
- 最小下一步：固定R1.3规则不继续全局调参，先做四个完整周期簇的逐簇留出/逐簇剔除稳定性分析，并对高敏感阈值对应记录做有限人工错例复核；若结果仍依赖单一周期簇，则降低标签粒度或保留未决，不强行冻结。
