# Phase 2 验证指南

当前可执行的基线命令为仓库根目录下的 python firmware/tests/run_all.py。需 Python、主机 GCC。后续构建需 Pico SDK 与 ARM 工具链。四目标和回放工具已实现。USB 描述符测试需 Pico SDK 中的 TinyUSB 头文件，可设置 PICO_SDK_PATH。先核对[哈希清单](baseline.sha256)。UF2 与备份必须保持原样，描述符源码哈希用于标识修改前版本，旧目标比较编译后的接口内容。只在授权的现场测试中操作硬件。

## 主机自动测试

- H1 · 在空白、非基线目录执行 cmake -S firmware -B firmware/build/phase2 -G Ninja -DCHU_BUILD_NATIVE=ON -DCMAKE_BUILD_TYPE=Release 和 cmake --build firmware/build/phase2 --target chu_pico chu_pico_touch_pad chu_pico_native chu_pico_touch_pad_native。检查四个独立 UF2、原 UF2 及备份哈希、旧配置布局、两种板型调度和三套既有回归。逐项比对旧 HID 报告字节、字符串 0～119、接口号、端点、IAD、长度和实验版第三 CDC。
- H2 · 运行 python tools/slider_replay.py --self-test。逐字节、每个切点、多个连续帧、255 字节全 FF/FD、校验为 FF/FD、非法转义、坏和、未知命令、错误长度、99/100 ms 半帧间隔。核对五个固定向量及下一帧恢复，坏帧零动作。输出原始十六进制、方向、单调时间、预期与实际；失败退出非零。
- H3 · 回放 10→F0→01→03→03→02→05→04→04→01，逐项核对契约响应和静默。覆盖单键 32 项、全按、全放、跨芯片、复位和断开时遗留半帧。01/05 与到期重合不重复。
- H4 · 虚拟时钟从 0 启动，在 (0,60000] ms 内每 12 ms 收到一帧，共 5000 帧。另测跳过 60 ms、连续 2 秒不可写、部分写、控制队列满、停止与断开。断言上限、帧完整性、合并计数及无历史补发。检查调度期间原输入处理仍推进。
- H5 · 逐一回放 31 灯位 × 三原色、全灭、亮度 0/1/63/64/255。混合模式在 999/1000 ms 检查优先级与回退，覆盖 HID 分包、压缩、半帧断线及三模式切换，核对地面释放和 AIR 保留。

## 实板测试

- B1 · 分别记录板型、固件哈希、Windows 版本和 USB 树。旧版到实验版升级以及干净环境枚举各一次，按接口定位串口，确认 3 HID、3 CDC 和资源分配无失败。复测 CLI、Aime 和保存的校准。回退旧版后应恢复 2 CDC。
- B2 · 运行 python tools/slider_replay.py --port COMx --scenario p0 --log capture.jsonl，先在 CLI 执行 slider mode native，COMx 换成独立 Slider 口。需要 pyserial 和不存在的日志文件。--scenario load 加入灯光，--cycles 10 仅重复开关串口。物理重连另测。测 32 键及上下左右四角，核对实物与线序。十次断开重连均不串帧，未重新启动前无周期输出。记录 DTR、关闭端口和物理拔线区别。
- B3 · 低亮度逐灯测 31 区、三色、首尾和分隔位，记录照片与索引。三模式并发 HID 和串口灯光，核对断线回退、无地面重复计入、AIR/读卡/配置可用。
- B4 · 同机同板分别测旧版空闲、实验版空闲、持续上报并每秒 60 帧灯光、主机暂停读取 2 秒后恢复。每组 60 秒，测前 health reset，结束后 health，期间不连续打印。另存 USB 收包时间。touch_pad 五路在线时建议每组平均 ≥990 轮/秒、超期 ≤1%、无新增总线错误、每路 AIR ≥390 轮/秒。无背压上报窗口建议 5000±5 帧、接收间隔 P99 ≤15 ms。背压组只验恢复与旧输入可用，不套用收包阈值。旧板与同板基线对比，循环率下降不得超过 5%。记录异常，不把 USB 到达间隔当作触摸延迟。

## 待确认

原厂响应及方向、实装设备和目标软件配置见[证据表](verification.md)。缺少板型或读卡模块时标为未测，不以模拟结果补记。
