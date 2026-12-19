# Phase 1 验收记录 · 2026-12-17

## 已执行

- Git main，HEAD 6f42d87，保留已有本地修改。启动前跟踪文件中 .vscode/settings.json、firmware/CMakeLists.txt、firmware/pico_sdk_import.cmake、firmware/src 下 commands.c、slider.c、slider.h 已有修改。未跟踪的 UF2、测试和路线图亦已存在。
- [baseline.zip](baseline.zip) 保存 38 项文件，已逐项比对。包含 firmware/src、固件顶层 CMake 输入、原有 UF2 及备份、两组测试和网表快照。见 [SHA-256 清单](baseline.sha256)，路径相对仓库根。未打包 SDK、子模块或整个仓库。无法由文件哈希推断设备已刷版本。
- [netlist.json](netlist.json) 来自嘉立创专业版 4.1.128 的 pico-chunithm / touch_pad / P1，格式为每项包含位号、器件名、引脚列表，每个引脚包含编号、名称、网络。113 个器件，GP2、16、17、19 及 K1～K32 集合、LED_IN 至 LED31 串联关系检查通过。本轮未重新导出 PCB，历史 PCB 结论见路线图。
- 在仓库根执行 python firmware/tests/slider_mapping.py 通过，覆盖 32 键、校准目标、按住、释放和计数。
- 执行 python firmware/tests/backport_regression.py 通过，覆盖 HID 重试、载荷和刷新、MPR121 失败读取、128 种滤波设置和循环超期。现有用例不能证明真实总线恢复。

## 待执行

| 验收 | 操作与记录 | 状态 |
|---|---|---|
| FR01 | 独立构建两板，记录工具链、产物哈希；枚举并比对 HID、CDC、校准及回退 | 待实施 |
| FR02/03 | 注入单外设故障，记录错误计数、健康通道和恢复时间；实测 SCL | 待实施及实板 |
| FR04 | 单独触发 K1～32，逐灯 RGB 点亮 31 位，记录帧和物理位置 | 待实板 |
| FR05 | 同一电脑、线材和外设，比较空闲、连打、灯光与 AIR 并发、断线时的周期分布 | 待实施及实板 |

待确认设备当前固件版本、测距型号与数量、U58 读卡模块、旧板样机和逻辑分析仪可用性。未刷机、未改 EDA。后续数据追加到此处。


## Phase 1 ? Release UF2

- firmware/build/src/chu_pico.uf2  171520 bytes  SHA-256 c23c430fa35be7e8abd19bb1d1bc6b1f6c5d97324e9230d6877336ba35c2ab71
- firmware/build/src/chu_pico_touch_pad.uf2  171008 bytes  SHA-256 5f10982c6ba7f78d5f354131425db1f9c36a9a90c61add95b2517534b3259b67

### 本轮结果（替代上方待实施状态）

分支 001-touch-pad-stability，基点 6f42d87。T004～T011 的主机工作完成。T005 变更前基准为 baseline.zip 内旧版模拟时钟与既有回归，真机性能基线归入 T015。未执行刷机、提交或暂存。

- Pico SDK 2.1.0、Arm GNU 13_3_Rel1、Release。仓库根执行 cmake --build firmware/build --target chu_pico chu_pico_touch_pad -j 8。两个 UF2 的块编号、总数、头尾和 RP2040 family ID 通过检查。固件根目录原 UF2、备份、USB 描述符、TinyUSB 和配置头文件均与 baseline.sha256 一致。
- 依次运行 python firmware/tests/backport_regression.py、python firmware/tests/slider_mapping.py、python firmware/tests/phase1.py，全部通过。旧版和新版模拟调度唤醒时刻均为 1000、4500、5500 us。新版模拟工作时间 100、3500、100 us，1 次超期。此数据不能表示硬件性能。
- 两目标均覆盖 10 轮 NACK、短写、短读、超时及复用器失败，每轮恢复后运行 100 帧。模拟首颗触摸芯片错误和恢复各 40 次，健康芯片继续读数。另测 Sharp 短读、VL53 缓存过期、选择失败后无下游读取、CLI 快照与清零。
- 模拟 PIO 验证旧板 GP2 53 位及左塔 6 位，touch_pad 仅 GP2 前 31 位，覆盖报告 4/5/6/11、BRG 纯色、全灭和 1 秒后本地回退。touch_pad 请求 400 kHz，旧版为兼容保留 620 kHz，后者高于 TCA9548A 额定上限。
- firmware/build/phase1-review.diff 相对 baseline.zip，仅含本轮 17 个源文件和测试文件的变化，已对临时基线执行 git apply --check。构建目录被 Git 忽略，清理前请留意。

### 留给实板验证的 T012～T015

1. 先确认原设备版本和可恢复镜像，保留原有校准记录。基线固件用 fps、USB 抓包或逻辑分析仪采集，原版没有 health 命令。分别记录主机枚举、接口数、既有快捷键、CLI 和读卡情况。
2. touch_pad 使用 chu_pico_touch_pad.uf2。运行 health 查看 SDK 返回的频率，另用逻辑分析仪核对 GP17。检查三片 MPR、实际已装 CN 和 MUX。missing 为首次上线前失败的探测次数。传感器故障模拟应使用安全的测试夹具。检查失效输入释放、健康通道、恢复时间及校准重放。
3. 按 1A、1B 至 16A、16B 逐键，按物理方向检查 LED1 至 LED31、分隔位和 RGB 纯色。对照旧板序列。
4. 每组负载先执行 health reset，再运行 60 秒后执行 health。对照空闲、连打、AIR 与灯光并发、故障恢复。reset 只清计时，设备计数保留。分位数按 100 us 分桶，编号 n 表示 [100n,100(n+1)) us，100 表示至少 10 ms。CLI 输出本身影响后续采样。另记录 USB 抓包，不把循环时间当作端到端延迟。

限制：VL53 初始化校准仍为有界同步等待，单次轮询上限 200 ms，重新初始化可能影响 USB 服务。PN532 使用原有外部库，本轮仅保护复用器选择与初始化入口。未测物理总线持续拉低、真实传感器恢复、实际 USB 时序和灯光方向。硬件结果确认前不关闭 Phase 1。

### 2026-12-18 实板上传与初步验证

用户授权上传后，通过 COM7 的 update 进入 RP2 BOOTSEL，写入上述 touch_pad UF2，写前 SHA-256 匹配。重启后 COM6/COM7 重现，CLI 芯片序列号前后一致（尾号 63e6），新增 health 可用。display 文本一致，未读取原 Flash 镜像或重置用户配置。旧固件报告 Oct 8 2026，单次 fps 为 935/649。

60 秒观察记录见 firmware/build/postflash-health-60s.txt。41164 轮全部超出 1 ms，平均约 686 轮/秒，周期 P50/P95/P99 均在 1400～1499 us，最大 2529 us。三片 MPR、CN1～CN5 和 MUX 在线，所有错误计数为零。SDK 返回 400000 Hz，未测 SCL 波形。旧版单次 fps 仅作参考。需排查主循环预算，尚未验收逐键逐灯、断线恢复、读卡、USB 时序及游戏表现。

### 2026-12-18 · 400 kHz 下的轮询调度修复（当前已刷版本）

保留每轮三颗触摸芯片读取。touch_pad 每轮最多访问两路测距，五路全在线时各间隔 2～3 轮，未访问的通道保留最近读数。复用器选择失败时立即清除所有距离。旧板维持每轮五路。新增 health 分项耗时及成功轮询数，后者不能代表传感器内部新样本数。

- 当前 touch_pad UF2 SHA-256 为 5640BC33F38F1F497055F85421C6F484496B96A2FB7EB24D96AA07AFD3482464。上版另存 firmware/build/touch_pad_before_scheduling.uf2。当前旧板构建 SHA-256 为 BC666ADD825688FD2E95062624FD67DE65EEE3E57A349E526AF95EFBBCB22F69。
- 同板 COM7，display 与原配置一致。约 60 秒从 41164 轮全部超期改善至 60015 轮仅 1 轮超期，最大周期 1934 us。触摸平均 405 us，AIR 平均 389 us。工作耗时 P50/P95/P99 均在 800～899 us，周期均在 1000～1099 us。CN1～5 各 24006 次，三颗触摸、五路测距和复用器零错误。
- health 后紧邻的 fps 为 920。单独读取四次 Core 0 为 1001、997、1001、997。避免游戏时频繁打印长诊断。日志 firmware/build/scheduled-health-60s.txt 和 scheduled-fps.txt。两目标构建和三套主机测试通过，含 1000 轮逐路公平性与间隔检查。未测试实战手感、USB 端到端延迟或满载并发。


## 2026-12-19 性能复测

T015 的[同板对照](../003-touch-air-compat/performance/README.md)显示历史调度版与 RC7 空闲 60 秒分别扫描 60015 和 60018 次，各超期 1 次。历史配置并非受控的 001 前镜像，缺少 001 前同负载分位数。T012～T014 仍待实测，阶段保持开放。


## 2026-12-19 实板功能验收（部分通过）

同一块 touch_pad，Windows 11 26300。见 [T018 实板记录](../002-native-slider/verification.md) 和 [四个 UF2 的 SHA-256](../002-native-slider/board-rc7/session.txt)。

- T012 已回退至 [touch_pad 双 CDC](../002-native-slider/board-rc7/chu_pico_touch_pad.txt)，再恢复 [RC7](../002-native-slider/board-rc7/chu_pico_touch_pad_native.txt)。两次 display 与回退前相同。CLI、PN532 命令和恢复后扫描通过。模拟校准标志为 0，无法证明非默认校准保留。未做实卡、快捷键和另一板型实测。
- T013 两次启动 SDK 均报 400000 Hz，三颗 MPR、CN1～CN5、MUX 在线，错误为零。尚缺 GP17 波形、单路故障夹具、输入释放、健康通道和 USB 在故障期间的连续性、恢复时间与校准重放。串口 DTR 断开没有模拟传感器断开。
- T014 已完成 [Native 和 Hybrid 逐灯指令回放](../002-native-slider/board-rc7/lights.txt)。未获得逐键物理触摸、逐灯照片、首尾方向、分隔位和纯色目视结果。也未在双 CDC 固件逐灯实测。


### 2026-12-19 人工复测补充

见 [T018 操作者在场记录及原始数据](../002-native-slider/verification.md)。T012 补测 PN532 实卡，无卡→有卡→无卡通过。T013 缺 GP17 测量设备和故障夹具，未带电拔插外设。T014 在本机 touch_pad RC7 完成 32/32 独立按下释放、31/31 灯位、三原色、分隔灯和方向目视验证，串口输入与灯光均从左起。上排第 4 列曾出现约 78 ms 相邻双触发，跟灯复测 6 次均命中目标列，操作者确认接触中线，同列双触发另记。未实测另一板型。


## 2026-12-19 T012 记录补齐

[四目标哈希](../003-touch-air-compat/RC12.sha256)、[双 CDC 与三 CDC 枚举及实卡](../002-native-slider/verification.md)、[现有校准断电重读](../003-touch-air-compat/calibration/after-power.txt) 和 [RC12 校准状态](../003-touch-air-compat/calibration/rc12-motion.txt) 已存档。硬件证据来自同一块 touch_pad 的分阶段测试，普通旧板仅做构建检查。T013、T015 仍未完整验收。
