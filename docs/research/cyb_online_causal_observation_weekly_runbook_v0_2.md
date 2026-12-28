# 创业板在线因果观察面板：周度更新运行协议 V0.2

状态：MANUAL_RUNNER_READY / END_TO_END_NOT_YET_CERTIFIED。仅服务创业板399006研究观察，不是正式预警或交易系统。

## 本轮交付
- tools/cyb_online_causal_observation_update.py：周度追加更新器。
- tests/test_cyb_online_causal_observation_update.py：运行契约测试。
- 输入：周线技术特征、E20/E40/E60状态、六层因果周状态、在线低点确认事件账本。
- 输出：历史面板、状态转换账本、最新快照。

## 运行方式
在仓库根目录执行：
```bash
python tools/cyb_online_causal_observation_update.py --dry-run
python tools/cyb_online_causal_observation_update.py
python -m unittest tests.test_cyb_online_causal_observation_update -v
```

## 安全门
1. 四份上游输入必须存在；三份周度序列必须有共同最新完整周，否则DATA_PENDING。
2. 新周日期早于面板末行时拒绝执行，不覆盖历史。
3. 新周日期等于面板末行时返回IDEMPOTENT_NOOP，不重复追加。
4. 仅严格晚于面板末行的新完整周才追加一行。
5. 转换事件只比较前一周与本周状态，不读取未来收益、未来拐点或未来破位结果。
6. 参考低点只从首次可知周启用，不回填候选周；参考点更换后缓冲变化不跨参考点计算。
7. 数据源实际首次可用时间没有直接证据时继续写UNKNOWN_NOT_RECORDED。
8. 运行器不拉取行情、不调用外部数据源、不改变上游数据，不触碰前瞻影子账本。
9. 上游数据更新、指标计算和低点确认仍由既有独立流程提供。

## 字段语义
- 2%接近区只作描述，不是正式阈值。
- ACTIVE表示截至当周未破，不代表未来安全；INVALIDATED表示当周已知参考低点被跌破。
- BOTH_DETERIORATING要求RSI与MACD柱均较前周下降；方向不一致为MIXED。
- 趋势压力层数不映射为概率或仓位。
- L4/L5沿用既有六层账本；L6不升级，不作父级反转判断。

## 验收边界
本轮完成脚本、测试契约和运行协议入库及静态回读。GitHub连接器不能在仓库执行Python，因此尚不能声称真实仓库端到端运行。首次实际运行须在仓库runner或本地工作区先dry-run，再正式追加。

不新增或修改任何cron/schedule，不改旧workflow、旧仪表盘、旧六阶段、L3/L6、S/P、仓位阈值或前瞻影子账本。
