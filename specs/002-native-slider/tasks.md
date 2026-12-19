# Phase 2 · 实施任务

> 2026-12-19 [本轮收尾](../RC12.md)。未勾选项保留原验收条件，不自动续做。T018、T019 保留未覆盖条件，不追加兼容性或旧板测试。

已完成主机部分 T001～T017，T018～T019 待实板。路径相对于仓库根，验收编号见 [quickstart.md](quickstart.md)。本轮基线核对不代替实施时的检查。

## 准备与公共基础

- [X] T001 对照 specs/002-native-slider/baseline.sha256 保护原件，复跑 firmware/tests/run_all.py，记录实施基点。FR-001/010，SC-001。
- [X] T002 [P] 在 firmware/src/CMakeLists.txt 增加隔离的两种实验目标并核查四份输出目录。FR-001，SC-001。
- [X] T003 [P] 在 firmware/tests/slider_vectors.py 独立固定五个请求、非法序列、计时边界和七命令应答样例。FR-003/004，SC-002。
- [X] T004 [P] 在 firmware/tests/usb_layout.py 建立 H1 原版快照、实验版接口和字符串断言。FR-002/010，SC-001。

## US1 · 初始化与单次读取（最小交付）

- [X] T005 [US1] 在 firmware/tests/slider_codec.py 先写 H2 失败用例，覆盖容量、校验、全部切点、超时和恢复。FR-003。
- [X] T006 [US1] 在 firmware/src/protocol/sega_codec.c 与同名头文件实现独立流式编解码，跑 T005。FR-003。
- [X] T007 [P] [US1] 在 firmware/src/tusb_config.h、firmware/src/usb_descriptors.c 和 firmware/src/usb_descriptors.h 追加受开关控制的 CDC，核查端点和 DPRAM，跑 T004。FR-002。
- [X] T008 [US1] 在 firmware/src/protocol/sega_transport.c 和 sega_slider.c 实现会话、10/F0/01、32 路快照及有界收发。在 firmware/src/main.c 和 firmware/src/commands.c 接入实验入口与临时模式选择。FR-004/005/007/008。
- [X] T009 [US1] 在 tools/slider_replay.py 提供离线自检、串口选择、期望比对、JSONL 记录和非零失败退出。验证 H2 及 H3 单次子集。FR-009，SC-002。

## US2 · 周期与恢复

- [X] T010 [US2] 在 firmware/tests/slider_session.py 先写 H3/H4 的 32 键、重复启停、虚拟时钟、短写与断线用例。FR-004/005/008。
- [X] T011 [US2] 在 firmware/src/protocol/sega_slider.c 实现 03/04、12 ms 截止时间和最新快照合并。FR-004/005，SC-004。
- [X] T012 [US2] 在 firmware/src/protocol/sega_transport.c 和 firmware/src/commands.c 增加部分写、控制优先、重连清理及诊断，跑 H4。FR-008，SC-004。
- [X] T013 [US2] 在 tools/slider_replay.py 增加周期时序、断开恢复和日志汇总。FR-005/009，SC-003。

## US3 · 灯光与共存

- [X] T014 [US3] 在 firmware/tests/slider_lights.py 先写 H5，验证 31 区、亮度、超时、模式切换及 HID 释放。FR-006/007。
- [X] T015 [US3] 在 firmware/src/protocol/sega_slider.c 实现 02/05 及到期合并，在 tools/slider_replay.py 补齐 p0 场景。FR-004/006/009，SC-002。
- [X] T016 [US3] 在 firmware/src/main.c、firmware/src/rgb.c 实现独立灯态、完整交接及回退，核对三模式输入隔离与 AIR。FR-006/007/010，SC-003。

## 集成与现场证据

- [X] T017 将 H1～H5 纳入 firmware/tests/run_all.py，留存四目标日志和基线比对至 specs/002-native-slider/verification.md。FR-001/002/003/004/005/006/007/008/009/010，SC-001/002/004。
- [ ] T018 在获准实板上完成 B1～B3，将枚举、十次重连、键灯方向、读卡与回退证据写入 specs/002-native-slider/verification.md。FR-002/004/005/006/007/009，SC-003。
- [ ] T019 完成 B4 并在 specs/002-native-slider/verification.md 汇总性能和 U1～U4 未决项，区分实验与原厂结果。FR-008/010，SC-004。

## 顺序与并行

T001 后 T002～T004 可分文件准备。公共基础完成后 T005→T006 与 T007 可并行；T008 等待两路完成。之后依次完成 US1、US2、US3，每组先运行独立用例。T017 通过后再进行现场测试。缺少实物时保留未验证状态。
