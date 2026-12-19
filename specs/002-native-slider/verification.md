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
| B4 性能 | touch_pad 达标，旧板待测 | [各组 health、时间戳、超期与误差](../003-touch-air-compat/performance/README.md) |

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


## 2026-12-19 性能复测

T019 的[实板记录](../003-touch-air-compat/performance/README.md)覆盖 touch_pad 空闲、持续上报写灯及暂停读取，均达到 B4 建议指标。旧板同负载对照尚缺。U1 原厂应答与版本、U2 物理方向与强度、U3 Windows 缓存与游戏绑定、U4 旧板及实卡仍待确认。已验证本机三路 CDC、手柄上报和独立寻卡后恢复，寻卡并发不列入门槛。


## 2026-12-19 实板功能验收（部分通过）

T018 保持开放。仅测 touch_pad，游戏关闭，已恢复 RC7、Redboard、镜像开、Joy 开、NKRO 关、亮度 128。未发送 save、factory 或校准命令。

### B1 枚举与回退

[Windows 11 26300、串口映射、四个构建哈希及初始状态](board-rc7/session.txt)。Get-PnpDevice -PresentOnly 筛选 USB VID_0F0D&PID_0092，RC7 的 MI_00/01/02 为 HID，MI_03/05/07 分别为 CLI COM7、Aime COM6、Slider COM5，状态全 OK。刷入同次构建的 [普通 touch_pad](board-rc7/chu_pico_touch_pad.txt)，保留三 HID 及 COM7/6，MI_07 消失，PnP 全 OK。重新刷入 [Native RC7](board-rc7/chu_pico_touch_pad_native.txt) 后恢复原三个串口。使用已有驱动缓存，未测试干净 Windows、另一个板型或历史原始固件。

三次 display 完全一致。RC7 切换前后 tune show 中的校准标志、5 个 AIR 修正、32 个 idle 及 32 组 noise/gain 共 70 项一致。analog=0、calibrated=0，未覆盖非默认校准。独立执行 Aime 0x32、40、42、41，[普通版](board-rc7/classic/reader.txt) 和 [RC7](board-rc7/reader.txt) 均通过检查，寻卡约 72/73 ms。停止后五秒扫描 5007/5009 次，均无总线错误。尚未验证真实卡片和游戏登录。

### B2 串口会话

- [十次开关 COM5](board-rc7/cycles-summary.json) 使用 slider_replay.py --scenario p0 --cycles 10 --seconds 3，每轮先验静默，重复启动与停止，每轮收到 250 帧，2560 项检查全部通过。原始日志在本机 firmware/build/rc7-board-cycles.jsonl。
- [十次上报中撤销 DTR](board-rc7/dtr.txt) 均从 DTR=1 stream=1 变为 DTR=0 stream=0 queue=0。清掉 Windows 端残留后再拉高 DTR，静默检查和单次查询通过。未做十次物理拔插，未覆盖断开瞬间主机缓存的旧字节。32 键和四角待人工触发。

### B3 灯光与模式

[实板记录](board-rc7/lights.txt)。Redboard 对串口查询保持静默。Native、Hybrid 各用 0x05、亮度字节 6、BRG 单通道 128，依次红绿蓝整条、每色索引 0～30、最后全灭。两组各 97 次均返回 32 字节输入。未实测灯珠发光、左右与分隔位、HID 和串口竞争时的可见回退、地面重复输入、AIR 动作。health 最大周期 186357 μs 来自含 CLI 大量输出的累计窗口，未定位来源，不能作为纯写灯性能样本。


### 2026-12-19 操作者在场验收

- [四角](board-rc7/touch-1797644063508759200.txt) 与 [两排](board-rc7/touch-1797644110336647400.txt) 均使用 Native 0x03，文件中为从 1 开始的回复位置。操作者确认依次左上、左下、右上、右下，结果 1、2、31、32。两排均从左向右，先上后下，基本每处两次。66 次按下，32/32 均独立触发并释放。38.032 s 第 7 位同时出现第 5 位约 78 ms。不能据此判定硬件故障。
- [Redboard HID](board-rc7/joy-1797644325184729700.txt) 报告 ID 1，轴异或 0x80808080 后按 1 起算。四角为 31、32、1、2。后续指定第 3、4 列但收到第 4、5 列，含上下同按。不同接口的位序不能混用。
- [Native 目视](board-rc7/visual-1797644220651648400.txt) 操作者确认整条红绿蓝、索引 0→30 从左向右、红主区绿间隔、最后仅绿色分隔灯，未见缺灯。未收照片。Native 输入与灯位一致，均从左起，与契约假定的右起相反。未更改固件或游戏映射。
- [红灯引导](board-rc7/guide-1797644385711007600.txt) 0x05 实测第 3、4 列交替三轮，6/6 命中亮灯列，无左右邻列响应，6/6 曾同时出现同列上下两个位置。
- [PN532 实卡](board-rc7/card-1797644285654916500.txt) 独立轮询，校验响应后记录卡数 0→1→0，随后停止。未保存 UID，未测试游戏登录。


操作者确认跟灯时触到灯附近或中线，因此同列双触发不计为上排单键误触证据。物理 USB 十次拔插按用户选择暂缓。未覆盖三模式下的双源灯光争用及实际游戏重复输入。[验收结束状态](board-rc7/final-health.txt) 为 Redboard、镜像开、亮度 128、Joy 开、NKRO 关，九个设备在线且错误计数均为零。
