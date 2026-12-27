# 纯价格历史路径标签器首轮回放 V0.1（研究结果，未验收）

- 数据：创业板指周线，849周，2010-05-31至2026-12-21。
- 候选锚点：底部回撤20/25/30%，顶部上涨20/30/40%；滚动窗口26/52周；episode冷却13/26周。
- 标签参数：宽松/中性/严格三档；未来13/26/52周分别分类。
- 本轮总配置：216组；逐事件标签：2142条。
- 重要限制：本轮属于第一版可运行规则化分类器，阈值是研究候选值；独立周期cluster暂用锚点所在52周分箱作粗略代理，不能视为严格牛熊周期识别；候选事件合并采用首次触发后冷却期去重，仍需人工抽查边界事件。
- 分类优先级：底部BO3→BO4→BO2→BO1→UNRESOLVED；顶部TO3→TO4→TO2→TO1→UNRESOLVED。窗口不足标记IMMATURE。
- 成熟比例只按事件数统计；同一cluster内事件相关，不能把episode数当独立样本量。
- 结果用途：检查标签覆盖、未解决率与参数敏感性；不发布条件概率，不作为实时预警或交易规则。

## 汇总数据

- B 0.2 / 26w / 13w / loose / 13w：事件13，粗略cluster 10，成熟13，未成熟0，类别 {"BO4":7,"BO1":2,"BO2":4}
- B 0.2 / 26w / 13w / loose / 26w：事件13，粗略cluster 10，成熟12，未成熟1，类别 {"BO4":7,"BO1":2,"BO2":3,"IMMATURE":1}
- B 0.2 / 26w / 13w / loose / 52w：事件13，粗略cluster 10，成熟12，未成熟1，类别 {"BO4":9,"BO1":3,"IMMATURE":1}
- B 0.2 / 26w / 13w / neutral / 13w：事件13，粗略cluster 10，成熟13，未成熟0，类别 {"UNRESOLVED":3,"BO3":1,"BO4":5,"BO2":2,"BO1":2}
- B 0.2 / 26w / 13w / neutral / 26w：事件13，粗略cluster 10，成熟12，未成熟1，类别 {"BO4":7,"BO1":3,"BO2":2,"IMMATURE":1}
- B 0.2 / 26w / 13w / neutral / 52w：事件13，粗略cluster 10，成熟12，未成熟1，类别 {"BO4":8,"BO1":2,"UNRESOLVED":1,"BO3":1,"IMMATURE":1}
- B 0.2 / 26w / 13w / strict / 13w：事件13，粗略cluster 10，成熟13，未成熟0，类别 {"UNRESOLVED":9,"BO1":1,"BO4":2,"BO2":1}
- B 0.2 / 26w / 13w / strict / 26w：事件13，粗略cluster 10，成熟12，未成熟1，类别 {"UNRESOLVED":7,"BO4":2,"BO3":1,"BO2":1,"BO1":1,"IMMATURE":1}
- B 0.2 / 26w / 13w / strict / 52w：事件13，粗略cluster 10，成熟12，未成熟1，类别 {"BO4":3,"BO1":2,"UNRESOLVED":6,"BO3":1,"IMMATURE":1}
- B 0.2 / 26w / 26w / loose / 13w：事件11，粗略cluster 9，成熟11，未成熟0，类别 {"BO4":6,"BO1":2,"BO2":3}
- B 0.2 / 26w / 26w / loose / 26w：事件11，粗略cluster 9，成熟10，未成熟1，类别 {"BO4":6,"BO1":2,"BO2":2,"IMMATURE":1}
- B 0.2 / 26w / 26w / loose / 52w：事件11，粗略cluster 9，成熟10，未成熟1，类别 {"BO4":7,"BO1":3,"IMMATURE":1}

完整参数组合见 `data/warning_system_v1/labeler_summary_v0_1.csv`；逐事件原因见 `data/warning_system_v1/labeler_episode_results_v0_1.csv`。
