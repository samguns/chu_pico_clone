# phase345-rc2 使用和回退

## 构建及主机检查
在仓库根目录运行。使用 Pico SDK 2.1.0、ARM GNU 13_3_Rel1、Ninja，设置本机 PICO_SDK_PATH、PICO_TOOLCHAIN_PATH 和 picotool_DIR。Python 3.12、主机 GCC 用于回归。保留 firmware/build/src 与 phase2 的原有文件。

~~~powershell
cmake -S firmware -B firmware/build/phase345 -G Ninja -DCHU_BUILD_NATIVE=ON -DCMAKE_BUILD_TYPE=Release
cmake --build firmware/build/phase345 --target chu_pico chu_pico_touch_pad chu_pico_native chu_pico_touch_pad_native
python -B firmware/tests/run_all.py
python -B firmware/tests/verify_native_build.py phase345
~~~

本次归档目录 firmware/build/phase345/phase345-rc2。按 SHA256SUMS 逐项核对。嘉立创板使用 chu_pico_touch_pad_native-phase345-rc2.uf2。无 touch_pad 的文件用于旧板。无 native 的目标不含新协议。UF2 可能因编译时间变化而改变哈希。

## Phase 3 · 配置串口
上电为 Redboard、二值、诊断关闭。配置 CDC 运行下列命令，Slider 数据 CDC 使用另一端口，Aime 端口保留。先移开双手，等传感器在线。每次校准需 32 轮共 256 次扫描，等 Calibration complete 后再开启模拟量。

~~~text
slider mode native
tune calibrate
tune gain 10 8
tune analog
tune show
slider status
~~~

逻辑键 0～31，增益 1～255，默认 8。idle 是空载滤波均值，base 是硬件基准左移两位。输出为 (base − raw − 峰峰噪声 − 1) × 增益，限制在 0～255，未触摸、零采样或掉线时输出零。RC12 校准或诊断时仍按四电极分组采集。普通模拟模式每轮最多额外读取一个寄存器，按电极轮询。新按下清除缓存后先读基准，后读滤波值。持续接触时沿用该次按下的基准，同一电极两次非零滤波采样间隔至少八轮。串口有待处理输入时，已按住电极的刷新到期后可额外让出两轮，再参与轮询。首次采样和松手不等待串口。多键同时按下会增加首次采样等待，空闲时 show 可能显示旧值。关闭所有采样功能后 show 显示最后缓存。强度并非压力。tune binary 立即恢复二值，slider mode redboard 回到 HID，Hybrid 时主机只绑定一种地面输入。模式不保存。校准、增益和 AIR 修正共用原保存机制，等待最后一次修改至少 6 秒并确认写入完成再断电。重启检查 tune show。

## Phase 4 · 实机采样
tune air 0 -3 将 CN1 修正 -3 mm。通道 0～4 对应 CN1～5，范围 ±100 mm。Native 目标按修正距离落入单层半开区间，五路按位合并。默认从 80 mm 起，每层 20 mm，200 mm 起无命中。旧目标仍使用原相邻层判定。读卡总线与 CN1 同为 CH0，需要实测共享设备。
各场景先 health reset，运行相同时长后取 health、slider status、stat。保存前后分别采样。对照 Phase 2 和 RC2 的 work、period、绝对周期偏差（100 µs 桶，100 表示至少 10 ms）、超期、读数、错误和恢复增量。Phase 2 缺少独立抖动桶时用同一外部记录方法。不能用主机串口到达时间替代板端扫描耗时。

## Phase 5 · 回放与比较
需 pyserial。COMx 换成已核实的 Slider CDC。日志文件必须不存在。先用二值 Native，diag 场景前执行 slider diag on，之后 slider diag off。模拟强度回放加 --analog。load 会设置低亮度灯光。循环开关 DTR 不等同物理拔插。

~~~powershell
python -B tools/slider_replay.py --port COMx --scenario p0 --cycles 10 --log reconnect.jsonl
python -B tools/slider_replay.py --port COMx --scenario diag --log diag.jsonl
python -B tools/slider_replay.py --port COMx --scenario load --seconds 3600 --log load.jsonl
python -B tools/slider_compare.py reference.jsonl candidate.jsonl --board BOARD --game VERSION --host HOST --source SOURCE
~~~

比对时填写实际板号、游戏版本、主机环境与原始样本来源。用相同刺激和事件顺序的两份 JSONL，包含 time_ns、direction（tx/rx）和 raw 十六进制串，允许分包。工具比较完整有序帧和开端口事件，输出输入哈希，首个差异返回非零。时间只检查单调性，不判断时序等价。异常字节用独立故障注入日志分析，不能当成有效帧。长稳 1 小时为建议首轮，不代表已执行。

## 回退
先停止主机访问，必要时使用 BOOTSEL 进入 RPI-RP2，核对板型后仅复制一份已核验的旧 UF2。嘉立创板 Phase 2 Native 位于 firmware/build/phase2/src/chu_pico_touch_pad_native.uf2，SHA256 为 29487cbb118445ba6aeb4da2a8f615afd40090e14c85a022ebb1360ff641ea8e。Phase 1 见 firmware/build/src/chu_pico_touch_pad.uf2，SHA256 为 5640bc33f38f1f497055f85421c6f484496b96a2fb7eb24d96aa07afd3482464。旧版忽略扩展配置，回退前记录 tune show，避免恢复出厂或擦除整片 Flash。

## RC2 板型修正
嘉立创 touch_pad 未使用 VL53L0X。RC1 作废。两个 touch_pad 目标仅保留已有的 GP2Y0E03 兼容测距路径（0x40），实际模块型号仍待确认。通用旧板保留原驱动。Phase 1 和 Phase 2 历史回退镜像仍含旧自动探测行为。

