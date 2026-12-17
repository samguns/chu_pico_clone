# Phase 2 验证证据 · 2026-12-18

## 已执行的基线检查

- 主分支 main，HEAD f177d4f 已合并 Phase 1。开始时仅 .gitignore 有本地修改。Spec Kit 0.15.1 已初始化，Codex skills / PowerShell。未重复初始化，无 extensions.yml。当前功能由 Spec Kit 切换为 002-native-slider，Git 未切分支。
- 运行 python firmware/tests/run_all.py 退出码 0。[输出](regression.log)包括 backport_regression.py 的 HID、读失败、滤波和计时，slider_mapping.py 的 32 键映射，以及 phase1.py 对两板的故障恢复、轮询和 LED 回归。它们均不测试新协议。
- [15 项清单](baseline.sha256)记录运行前 SHA-256，回归前后比对无变化。协议包与路线图所列包哈希一致。两份现有 build/src UF2 与 Phase 1 末次记录一致。未重新编译或刷写。firmware/src/CMakeLists.txt 当前没有将 UF2 复制回固件根目录的命令。使用独立构建目录避免覆盖 build/src 原件。清单含本地忽略文件，其他检出环境缺件应标注缺失。
- chu_pico 使用 BOARD_CHU_PICO、620 kHz、每轮五路、GP2 53 位。chu_pico_touch_pad 另定义 BOARD_TOUCH_PAD、400 kHz、每轮两路、GP2 31 位。历史 touch_pad 约 60 秒 60015 轮、1 次超期，仅作[对照](../001-touch-pad-stability/verification.md)。

## Phase 2 验收进度

| 组别 | 状态 | 后续附件 |
|---|---|---|
| H1 双板四构建和接口比对 | 主机通过 | 构建日志、哈希、描述符差异 |
| H2/H3 编解码与七命令 | 主机通过 | 向量、逐帧期望与实际 |
| H4/H5 调度、背压、灯光、模式 | 主机通过 | 虚拟时钟、队列水位、灯帧 |
| B1 枚举和回退 | 未上板 | USB 树、Windows 版本、接口映射 |
| B2/B3 输入、重连和灯光 | 未上板 | 双向日志、32 键和 31 灯表、读卡记录 |
| B4 性能 | 未上板 | 各组 health、时间戳、超期与误差 |

## 待确认条件

| 编号 | 当前依据不足 | 解除条件 |
|---|---|---|
| U1 | 10/F0/03/04/05 的真实应答、F0 身份字段及版本差异 | 有明确板号与软件版本的初始化双向抓包 |
| U2 | K1 物理方向、首灯位置、触摸有效值和亮度上限 | 本板逐项测试，原厂值另需目标设备样本 |
| U3 | Windows 缓存、CDC 可用性、DTR、主机 COM 绑定与重复输入 | 目标软件及驱动版本、干净枚举与升级实测 |
| U4 | 旧板样机、PN532、USB 资源和并发余量 | 实装清单、端点分配检查和满载测试 |

每次追加日期、板型、构建哈希、环境、用例编号、预期、实测、判定和附件路径。未确认原厂值前只可声明实验契约结果。

## 实施记录 · 2026-12-18

分支 002-native-slider，基点 f177d4f。执行前核对 15 项基线并复跑三套回归，全部通过。新产物使用独立目录，原 UF2 和备份 SHA-256 不变。重新编译的旧目标整体哈希与历史产物不同，USB 配置和三份 HID 描述符逐字节相同。

- [构建日志](build.log) · Pico SDK 2.1.0、ARM GNU 13_3_Rel1、Release、CHU_BUILD_NATIVE=ON。运行 python firmware/tests/verify_native_build.py，依据 ELF 符号从实际 UF2 读取描述符，核对块号、地址、家族和报告。实验版配置长 282 字节，9 接口；旧版 216 字节，7 接口。CDC RAM 为链接符号大小，硬件 DPRAM 余量尚未实测。
- [主机测试](host-tests.log) · python -B firmware/tests/run_all.py 通过。虚拟时钟 60 秒 5000 帧。4 个控制应答、1 个最新周期快照。模拟 DTR、短写、地面释放和 AIR 保留通过。硬件端点仍待验证。
- [PC 工具](../../tools/slider_replay.py) · 自检无需串口。现场使用 pyserial 和 DTR。上电默认 redboard，slider mode native 或 slider mode hybrid 仅切换运行态。slider status 查询统计。Hybrid 需主机只绑定一个地面输入来源。双核灯态交接在 sega_transport.c 完成，复用原 rgb_set_brg，无需改变 rgb.c。
- T018 和 T019 待验。未刷机、未改 EDA。F0 使用 CHU-PICO-P2 模拟标识，亮度、方向和触摸值依据实验契约。尚未验证游戏或原厂兼容性、实板性能及 Windows 枚举。
