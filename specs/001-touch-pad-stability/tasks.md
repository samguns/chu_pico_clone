# Phase 1 任务

> 2026-12-19 [本轮收尾](../RC12.md)。未勾选项保留原验收条件，不自动续做。T013 缺少仪器和夹具，T015 缺少升级前同负载基线。

## 基线
- [x] T001 [US1] 记录工作区、固件与 USB 源码、UF2 哈希，校验 baseline.zip。
- [x] T002 [US3] 从 P1 导出 netlist.json，检查 GP2、16、17、19、32 个 K 网络和 LED1～31 链。
- [x] T003 [US1] 运行 firmware/tests 下的两组已有回归并记录结果。

## 实施
- [X] T004 [US1] 在 firmware/src/CMakeLists.txt 隔离两板输出，编译两目标并比较原 UF2 与 USB 描述符。
- [X] T005 [US4] 在 firmware/tests 增加模拟时钟用例，在 main.c、commands.c 增加按需计时查询，采集变更前基准。
- [X] T006 [US2] 先添加 I²C 故障注入，覆盖短读写、超时、NACK、切换失败、持续离线和恢复。
- [X] T007 [US2] 在 board_defs.h、slider.c、air.c 统一 touch_pad 的频率与复位路径，验证 FR02。
- [X] T008 [US2] 修正驱动和通道调用点，增加有限重试、状态释放、恢复与错误计数，跑 T006。
- [X] T009 [US3] 在 firmware/tests 捕获模拟 PIO 输出，对照旧版完整序列和前 31 位。
- [X] T010 [US3] 在 rgb.c 按板型限定发送，验证 HID 报告及本地灯效回退。
- [X] T011 [US4] 验证 CLI 快照与注入次数、时间分布及超期统计，复跑所有主机测试。

## 现场验收
- [X] T012 [US1] 在 verification.md 补充两种构建哈希、真实 USB 枚举、CLI/Aime 和已有校准验证。
- [ ] T013 [US2] 记录 SCL、外设断开恢复、健康通道与 USB 连续性。
- [X] T014 [US3] 记录逐键逐灯、纯色、分隔灯及左右方向。见 [touch_pad RC7 实测](../002-native-slider/verification.md)，另一板型实物未测。
- [ ] T015 [US4] 比较升级前后同负载计时并汇总未决项，满足 FR01～05 后再关闭阶段。
