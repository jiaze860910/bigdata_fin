# 创业板在线因果观察面板：V0.2独立验收审计

日期：2026-12-29
分支：warning-system-v1
状态：STATIC_DATA_AUDIT_PASS / PYTHON_EXECUTION_PENDING / HISTORICAL_REPLAY_PENDING

## 1. 本轮检查范围

检查对象：
- data/warning_system_v1/cyb_online_causal_observation_panel_v0_1.csv
- data/warning_system_v1/cyb_online_causal_observation_transitions_v0_1.csv
- tools/cyb_online_causal_observation_update.py
- tests/test_cyb_online_causal_observation_update.py
- .github/workflows/cyb-online-observation-qa.yml

本轮通过GitHub文件读取对历史面板和转换账本做独立结构审计；没有把文件读取或静态检查描述成Python运行测试。

## 2. 历史面板结构审计结果

| 检查项 | 结果 |
|---|---:|
| 历史周度记录 | 849 |
| 起始周 | 2010-05-31 |
| 最新周 | 2026-12-21 |
| 日期严格递增 | PASS |
| 周日期重复 | 0 |
| 规则状态全部为描述性观察 | PASS |
| data_asof与week_date一致 | PASS |
| data_known_at均保留UNKNOWN_NOT_RECORDED | PASS |
| E20/E40/E60状态字段均为0/1 | PASS |

## 3. 转换账本结构审计

- 转换记录：799条。
- 按week_date + event_type + component检查，未发现重复事件键。
- known_at保留UNKNOWN_NOT_RECORDED；不将周结束日或文件提交时间冒充供应商首次可用时间。

## 4. 当前发现的验收边界

1. 现有849周面板是既有历史研究产物；本轮尚未用V0.2新脚本从原始输入逐周重新生成849行，因此不能宣称历史重放一致。
2. 当前测试文件主要是契约级检查，不足以证明数值计算、参考低点替换、缓冲跨参考点重置、低点破位、重复运行等边界均正确。
3. 新增GitHub Actions QA workflow文件已入库，但GitHub Actions API当前未返回可读取的workflow运行记录；本轮没有取得成功运行日志，不能宣称CI已通过。
4. 因未在真实Python runner执行脚本，dry-run、正式追加和第二次幂等运行仍待实测。

## 5. 风险与处理建议

在完成真实Python runner验证前：
- 不把V0.2更新器接入任何定时任务。
- 不让它覆盖或重建现有849周面板。
- 不把更新器生成的状态作为正式预警或仓位依据。
- 保留原历史面板、原转换账本和影子账本不动。
- 首次执行先在临时副本运行，比较候选输出；通过后再允许追加新周。

## 6. 验收结论

本轮通过的是历史文件结构与关键字段一致性审计，不是完整算法验收。

当前成熟度：
- 历史面板数据结构：PASS
- 转换账本结构：PASS
- 更新器代码静态入库：PASS（仅确认文件存在并可回读）
- Python语法/单元测试：PENDING
- 849周逐周历史重放一致性：PENDING
- 重复执行与故障注入：PENDING
- GitHub Actions实际运行：PENDING

下一步应先获得可执行Python的仓库runner，对更新器进行临时目录端到端测试，并实现独立历史重放对照器；不应以扩大研究指标或调整信号阈值替代软件验收。