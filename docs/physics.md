# 无线实验的数值约定与复现

每个实验由工程中的节点、连线、参数、时钟和随机种子定义。下列工程均可在工作台编辑，也可用本地 CLI 运行。示例使用仿真信号和假设参数。解析对照、数值一致性和现场测量是三类独立证据。结果文件的完整性校验只证明归档内容可核对。

## 从一份工程开始

安装仓库依赖后，在仓库根目录打开 PowerShell。将输出目录放在仓库外。下例用同一接收网格对照两种接收机。

```powershell
$project = 'examples/radio_cdl.json'
$out = Join-Path ([IO.Path]::GetTempPath()) ('dt-' + [guid]::NewGuid().ToString('N'))
python -m deeptelecom experiment validate $project
$run = python -m deeptelecom experiment run $project --out $out --force | ConvertFrom-Json
python -m deeptelecom experiment verify $run.folder --sha256 $run.sha256
python -m deeptelecom experiment query $run.folder ber.metrics
python -m deeptelecom experiment query $run.folder tracked_ber.metrics
```

| 工程 | 要改的参数 | 可核查的输出 |
| --- | --- | --- |
| [OFDM](../examples/radio_ofdm.json) | `paths.paths` 中的时延、复增益和多普勒，`prefix.cp`，`sync.advance` | `sync.metrics` 的窗口起点、频偏和相关峰，`ber.metrics` 和 `evm.metrics` |
| [CRC 检错](../examples/radio_crc.json) | `attach.polynomial`、载荷长度、波形信噪比 | 每块 `check.valid`、全部载荷的 `ber.metrics` |
| [软判决与稀疏码](../examples/radio_ldpc.json) | `code.information_bits`、显式校验方程、`soft.method`、`decode.iterations` | 编码比特和载荷比特的误码率、译码迭代次数、CRC 失败数 |
| [移动链路](../examples/radio_moving.json) | 车辆轨迹、几何和信道时钟，`propagate.station`、`receiver` 与 `first_frame` | `link.paths`、`link.cfr`、`propagate.waveform` |
| [单站与双站散射](../examples/radio_echoes.json) | 散射截面、射频遮挡体、收发阵列、`direct`、`opaque`、`noise_bandwidth_hz` | `mono.observed`、`bi.observed` 与三路连续 IQ |
| [互模糊函数](../examples/radio_ambiguity.json) | 站间距、双站参考、延迟上限、积分窗和多普勒搜索区间 | `mono_peaks.detections` 单站距离与 `bi_peaks.detections` 双站超额路程 |
| [相机与射频遮挡](../examples/optical_world.json) | `camera.mount`、视场角、姿态、曝光偏移与读出噪声 | `camera.time`、`camera.pixels`、`moments.features` 与同场景的距离和信道 |
| [气象和反射](../examples/radio_weather.json) | `weather.rain_rate_mm_h`、液态水含量、`ground.surface` | `weather.loss` 的气体、雨、雾三列，`dry.metrics` 和 `wet.metrics` 的载波功率增益 |
| [TDL](../examples/radio_tdl.json) | `tdl.profile`、`tdl.delay_spread_ns`、`tdl.speed_m_s`、`urban.los` | `tdl.profile` 的延迟、归一化功率和镜面标志，`tdl.coefficients` 的振荡器系数，`urban.loss` |
| [CDL](../examples/radio_cdl.json) | `cdl.profile`、`cdl.coupling_seed`、速度方向、`train.interval` | `cdl.rays` 含每条射线的角度、增益和多普勒，两个 BER 输出均按误码率、错比特数、总比特数排列 |
| [信道观测与预测回放](../examples/radio_replay.json) | `probe.interval_samples`、`probe.window_samples`、`probe.noise_variance`、`split.test_rows` | `score.metrics` 在留出集上对照仿真抽头标签，`residual.metrics` 比较同一波形通过不同回放信道后的差异 |
| [单站雷达](../examples/radio_radar.json) | `truth.targets`、训练单元与保护单元、名义虚警概率 | 检测掩码、峰值列表和 `match.metrics`，空目标列表可作纯噪声对照 |
| [MATLAB LTE 与 Sionna RT](../examples/radio_lte_sionna.json) | 前缀长度、扩频长度、保护间隔、RT 场景与接收噪声 | 四路波形 NMSE、两路 PUSCH EVM、训练矩阵秩和条件数 |

TDL 示例包含保护间隔与速度的全因子对照。先核查总运行数和资源预估，再执行实验组。

```powershell
python -m deeptelecom experiment estimate-group examples/radio_tdl.json --group fading
python -m deeptelecom experiment group examples/radio_tdl.json --group fading --out $out
```

节点的 `ground_truth` 端口供仿真和评价使用。LS 估计器只读接收网格和 `prior` 导频。雷达检测器只读距离多普勒图。匹配器才读取目标标签。MATLAB 发射网格标为 `evaluation_label`。修改导频间隔会改变帧长和有效数据占比。比较估计器时应固定发送和接收数据并在 FFT 输出处分支。比较速度时需固定角耦合种子与初始随机场。独立重复时同时改变实验种子和 `cdl.coupling_seed`。

## 基带、时延和时钟

波形是复基带电压样本。载波和采样率用 Hz，时间用秒，距离用米。QPSK 和方形 Gray QAM 的星座平均能量为 1。OFDM 用居中频率顺序和酉 FFT。符号含 $N$ 个有用采样和 $N_{CP}$ 个前缀采样，符号时间为 $(N+N_{CP})/f_s$。

`channel.apply` 在完整样本序列上作线性卷积。第 $p$ 行是一个共用多普勒频率的 FIR。记录两端用零延拓。接收尾部由 `tail_samples` 决定。

$$
y[n]=\sum_p e^{j2\pi f_{D,p}n/f_s}\sum_\ell h_p[\ell] x[n-\ell].
$$

这保留了跨符号干扰和符号内的多普勒旋转。频域相乘仅适用于另行声明的近似。线性插值把分数时延分摊到相邻两点。可选 sinc 使用 Kaiser 窗，参数为 8.6，归一到单位直流增益，并增加 `half_width` 个采样的共同实现延迟。比较连续时延 CFR 和采样 FIR 时应计入滤波响应和实现延迟。[Sionna 时域信道约定](https://nvlabs.github.io/sionna/v2.1.0/phy/api/channel/wireless/time_domain.html)

`scene.taps` 选取静态快照。`channel.track` 从指定帧开始，按接收时刻选择已经可用的最近帧。几何位置保持到下一次几何更新。对于旧几何年龄 $\Delta t$，用 $\tau=\tau_0-f_D\Delta t/f_c$ 外推包络时延，用 $a=a_0 e^{j2\pi f_D\Delta t}$ 更新复增益。只对包络做线性插值，几何观测之间幅度和路径集合保持不变。负时延、独立校准锚点、采样混叠以及场景时间不足均会报错。急转弯和快速遮挡需要加密几何与信道更新。

两个节点都可用 `station_id` 和 `receiver_id` 指定场景对象，重排对象后仍选择相同链路。原有 `station` 和 `receiver` 按零基下标选择，未指定 ID 和下标时取第一个对象。同时给出 ID 与下标时，两者必须匹配。若同一接收对象有多路回波通道，需要用 `receiver` 区分。

路径和静态 FIR 始终表示单位激励下的电压增益。`channel.track` 默认 `power_mode="as_supplied"`，保留发射包络。接入 `scene.channel` 后，可显式选择 `power_mode="station_rms"`。对发射功率为 $P_{\rm dBm}$ 的站，其输入序列在传播前按下式缩放。

$$
x_{\rm tx}[n] = x[n]\frac{10^{(P_{\rm dBm}-30)/20}}{\sqrt{\sum_{k=0}^{N-1}|x[k]|^2/N}}.
$$

这里 $N$ 为已知离线发射序列的总采样数，含前缀与保护区，排除接收端延长的尾部。接收包络以 $\sqrt{\mathrm W}$ 为参考，模平方单位为 W。仅支持已知未标定的 OFDM、LTE、扩频波形及声明 `unit RMS` 的输入。零能量输入、重复施加功率、未知幅度约定和缺失站点功率均会报错。需要多站叠加时，将各站的同尺度同采样时钟输出接入 `waveform.sum`。

`ofdm.sync` 用已知前导匹配定时，用重复符号的相位差估计频偏。无模糊范围是 $|f|<f_s/[2(N+N_{CP})]$。可将 `advance` 设为前缀内的提前量，降低锁定最强路径时忽略早到分量的风险。[Moose 1994](https://doi.org/10.1109/26.328961)

`ofdm.estimate` 只用帧首导频。令 `ofdm.pilots.interval` 为正时，每隔指定数量的数据符号插入一块导频。`ofdm.track` 在前导中累积 LS 统计量，在帧内仅使用当前及此前已收到的导频。`ofdm.equalize_track` 按符号应用 ZF 或单位符号能量下的线性 MMSE。若接收机已进行定时和频偏校正，使用 `metrics.cfr_sync` 和 `ofdm.sync` 节点的窗口位置输出 `sync.metrics` 比较静态参考。EVM 与 NMSE 均不额外拟合增益或相位。

### 时变信道的逐符号参考

令 $N$ 为 FFT 长度，$C$ 为前缀长度，$n_s=s(N+C)+C$ 为第 $s$ 个有效接收窗口的起点。路径 $p$ 的实际离散抽头为 $h_p[\ell]$，归一化多普勒为 $v_p=f_{D,p}/f_s$。把单音输入代入 `channel.apply` 的接收时刻卷积，再投影回同一频点，可得 `channel.cfr_track` 的对角元素

$$
H_{s,k}=\sum_p\left(\sum_\ell h_p[\ell]e^{-j2\pi k\ell/N}\right)
\frac{1}{N}\sum_{r=0}^{N-1} e^{j2\pi v_p(n_s+r)} .
$$

这里 $k$ 是以 DC 为零的带符号频点。实现用等比数列求相量均值，按符号分块做 FFT。$v_p=0$ 时均值为 1。参考值包含实际分数延迟滤波器的群延迟。输入网格必须从零起始，未经同步，前缀覆盖所有滤波器抽头。独立频偏、其他串联信道和同步器重定位超出该模型。时域分支仍对连续 IQ 做卷积，保留载波间干扰。

`metrics.cfr_track` 以入选单元的误差能量总和除以参考能量总和。分母为零时报错。默认只选数据行，每行选择全部有效载波，包含末行未装载数据的位置。设置 `data_only=false` 可纳入导频行。两种口径都排除保护带和配置为空的 DC。单音对照与非零干扰检查见 源码包中的 `tests/test_cfr_tracking.py`。

## 检错、软解调与信道编码

`crc.attach` 与 `crc.check` 采用 [3GPP TS 38.212 V18.4.0 第 5.1 节](https://www.etsi.org/deliver/etsi_ts/138200_138299/138212/18.04.00_60/ts_138212v180400p.pdf#page=12) 的 CRC24A、CRC24B、CRC24C、CRC16、CRC11、CRC6。按位从高到低处理，寄存器初值为零，末尾无掩码。载荷多项式乘 $D^L$ 后除以生成多项式，附加 $L$ 位余数。可处理非整字节块，`payload_bits=0` 表示整条流为一个码块。校验失败仍保留载荷。零余数也可能发生漏检。测试包含[公开校验向量](https://reveng.sourceforge.io/crc-catalogue/all.htm)及独立的二进制长除对照。

`mod.llr` 对 Gray QAM 的每一位输出 $\log(P_0/P_1)$，正值偏向零。均匀先验和圆对称高斯噪声下，给定该位的星座点集合为 $S_b$，相应对数似然为 $\log\sum_{s\in S_b}\exp(-|y-s|^2/N_0)$，也可选最大项近似。正方形星座可在 I、Q 轴分别计算。参数 `variance` 是判决点处的复噪声方差 $N_0$。经过均衡后应重新标定。示例使用无信道失真的酉变换，时域白噪声方差直接绑定到软解调器。

`ldpc.design` 默认按种子生成半码率重复累加码，信息部分每行每列有三个非零元，校验部分为单位下双对角矩阵。也可用 `checks` 提供稀疏二元校验矩阵，每行列出从零开始的变量下标。含 $k$ 个信息位时，第 $i$ 行以校验位 $k+i$ 结尾，其余下标须小于它。每个信息位至少参与一次校验。`ldpc.encode` 按行解出校验位。`ldpc.decode` 使用[归一化最小和译码](https://www.mathworks.com/help/comm/ref/ldpcdecode.html)，每轮同时更新全部校验消息，逐块在通过全部校验或达到迭代上限时停止。未收敛块仍计入误码率。通过校验也可能译成另一个码字。

该实验不含 NR 标准基图、打孔和速率匹配。示例的 `raw_ber` 比较码字硬判决，`ber` 比较原始载荷。两者的比特集合不同，评估编码增益还需按相同信息位能量和业务约束另设对照。

## 传播、气象和阵列

对于距离 $d$，自由空间的场增益为 $\lambda e^{-j2\pi d/\lambda}/(4\pi d)$。两径模型将镜像距离的场乘以复反射系数后叠加。可指定常数系数，或使用材料曲线计算非磁性半空间的 TE 系数。设 $q$ 为入射方向与法线夹角的余弦，$s$ 为表面高度均方根值，单位为米。

$$
\epsilon_c=\epsilon_r-j\sigma/(2\pi f_c\epsilon_0),\quad
\Gamma=\frac{q-\sqrt{\epsilon_c-1+q^2}}{q+\sqrt{\epsilon_c-1+q^2}}
\exp[-2(2\pi s q/\lambda)^2].
$$

该近似忽略厚度和漫散射。单点人工参数代表显式假设。多点曲线仅在采样范围内插值。按频点标定的值只能用于相应频点。Sionna RT 的有限厚度材料和解析半空间边界条件不同。[Friis 1946](https://doi.org/10.1109/JRPROC.1946.234568) 与 [DeepTelecom 公式 2 至 4](https://arxiv.org/pdf/2610.14545#page=5)

`channel.weather` 对每条路径的每段长度分别计算 [P.676-13 气体](https://www.itu.int/rec/R-REC-P.676-13-202208-I/en)、[P.838-3 雨](https://www.itu.int/rec/R-REC-P.838-3-200503-I/en)和 [P.840-9 雾](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.840-9-202308-I%21%21PDF-E.pdf#page=4)。合计损耗 $L$ 以 dB 表示，只对复电压乘一次 $10^{-L/20}$。均匀大气下采用单程比衰减。气体与雨的模型频段为 1 至 1000 GHz，雾为 1 至 200 GHz。地面 TE 反射搭配水平雨极化。天气节点要求有明确分段长度且尚未加入天气效应的路径。场景求解器和 RT 在求解各自路径时处理天气。

`array.response` 使用局部 y-z 平面，阵列法向为 +x，沿列逐行编号。全局方位角由 +x 转向 +y，仰角从水平面向上。位置偏移 $\mathbf r_i$ 对应流形 $g_i e^{j2\pi\mathbf r_i\cdot\mathbf u/\lambda}$。`array.steer` 生成单位总功率的共轭转向权重，可量化相位。`channel.beamform` 在静态 Sionna 多端口矩阵上计算 $w_r^T H w_t$。输入权重已含相位方向，矩阵已含阵元增益。

## 统计信道的支持范围

标准依据为 [3GPP TR 38.901 v18.1.0](https://www.etsi.org/deliver/etsi_tr/138900_138999/138901/18.01.00_60/tr_138901v180100p.pdf)。`channel.3gpp` 使用表 7.4.1-1 的主公式和指定 LOS 条件。阴影可选独立高斯 dB 采样。输出的单径 CIR 采用额外假设的直线几何时延与相位。与 TDL 或 CDL 组合时，仅将 `loss` 连接到 `channel.large_scale`，避免额外叠加一条几何路径。

| 场景 | 适用距离 | 支持条件 |
| --- | --- | --- |
| UMi 街谷 | 水平 10 至 5000 m | 基站 10 m，终端 1.5 至 22.5 m |
| UMa | 水平 10 至 5000 m | 基站 25 m，终端 1.5 至 13 m 或 13.5 至 22.5 m。高处终端需另设 `uma_environment_seed` |
| RMa | 水平 10 至 10000 m，NLOS 上限 5000 m | 基站 10 至 150 m，终端 1 至 10 m，街宽与平均屋高各 5 至 50 m |
| InH 办公室 | 三维 1 至 150 m | 基站取 3 m |

路损模型要求载频大于 0.5 GHz 且小于 100 GHz，RMa 上限为严格小于 30 GHz。RMa 超过 7 GHz 的测量依据有限。当前不生成空间相关阴影和室外到室内穿透。

UMi 和 UMa 的折点距离按表 7.4.1-1 注 1 使用有效高度。对 UMa 高处终端，按该注给出的概率选取 1 m 或从 12 m 起每隔 3 m 的候选环境高度。候选值不超过终端高度减 1.5 m，终端高度在 13 至 13.5 m 的开区间内没有候选值。表中的折点计算使用 $3\times10^8$ m/s。附加单径的时延和相位采用 299792458 m/s。

`loss.attrs.los_probability` 给出表 7.4.2-1 的水平距离先验。InH 分别给出混合和开放办公室先验。高处 UMa 的表达式在 18 m 边界附近可能略大于 1，输出上限为 1。实际运行的 LOS 状态仍由 `los` 指定。配对信道实验应保留相同环境种子。独立链路应使用不同种子。

单独的 `channel.fading` 为每条输入路径生成期望功率为 1 的块衰落。Rayleigh 采用圆对称复高斯。Rician 采用 $(\sqrt K+z)/\sqrt{1+K}$，其中 $K$ 为线性功率比，$E|z|^2=1$。Nakagami 的功率服从形状 $m$、尺度 $1/m$ 的 Gamma 分布，相位均匀。[衰落模型](https://www.mathworks.com/help/comm/ug/fading-channels.html) 与 [Nakagami 分布](https://www.mathworks.com/help/stats/nakagami-distribution.html)

TDL 和 CDL 按第 7.7 节使用 0.5 至 100 GHz 载波，采样带宽上限 2 GHz。A、B、C 用于 NLOS，D、E 用于 LOS。表内归一时延乘以 `delay_spread_ns`。按线性功率归一化，时延参考点为首达路径。表值舍入和离散采样会产生 RMS 偏差。原始标准参数来自 [Sionna 2.2.1](https://pypi.org/project/sionna/2.2.1/) 的 `v19_2` 参数文件，按表 7.7.1-1 至 7.7.2-5 核对，许可见 [第三方声明](../THIRD_PARTY.md)。两个实验节点运行本地 NumPy 数值实现。

- TDL 按中点求积离散 Jakes 谱。第 $k$ 个频率为 $f_D\cos[\pi(k+1/2)/M]$，$f_D=v f_c/c$。每个抽头的正交复高斯振荡器独立。D、E 的镜面分量位于 $0.7f_D$，首径 K 因子为 13.3 和 22 dB。长时间记录应增加 `oscillators` 并观察自相关收敛。CIR 按相同多普勒频率合并，物理抽头另存于 `profile` 和 `coefficients`。
- CDL 使用全局球坐标下的单发单收各向同性阵元。每个散射簇按表 7.5-3 生成 20 条射线，簇内随机配对角度。实际多普勒由到达方向和接收机速度的内积决定。线极化投影采用表中 XPR 和第 7.5 节的相位矩阵。LOS 初相相对记录起点给定。当前不支持完整 CDL MIMO 矩阵、角扩展重标定、K 因子重标定或空间一致性。

`metrics.link` 在记录起点按相干求和计算载波功率增益，按每个 FIR 行的复增益模平方求和计算第二项，按合并 FIR 的能量计算全频带平均功率增益。只有逐路径存储的 CIR 才能将第二项解释为路径功率和。TDL 的行表示多普勒分量。

## 观测、预测与时域回放

[回放示例](../examples/radio_replay.json) 从 TDL-C 发出间隔 80 个采样点的单位冲激。每个接收窗固定为 16 个采样点，包含整段冲激响应。第一个快照在第 16 个采样点到达时可用。此时刻各抽头的瞬时复电压是独立标签。每个观测值包含对应采样时刻的多普勒相位与接收噪声。

前 1024 个快照用于训练岭回归。空出 16 个快照后，尾部 64 个快照用于评价。学习器只接收训练特征和训练标签。模型逐行处理当前观测，预测同一时刻的抽头。`channel.recorded` 保留观测角色，`channel.learned` 保留预测角色。两条支路都用 `channel.replay` 处理同一份带前缀的 IQ。接收波形间的残差与预测相对测试标签的误差有不同的物理含义。

### 绑定本地 CIR 或 CSI 资产

本地 Python 调用者可将获授权的 NPY 或 NPZ 导入工程。每行是一个快照，每个复数相邻两列按实、虚排列。CIR 按时延递增，CSI 是完整的 `fftshift` 顺序频点，间隔为 IQ 采样率除以频点数。当前导入层接受至多 128 个实数列和 32 MiB 文件，每个快照最多 64 个复数。下例假定已有 `capture.npz`，其中 `observation` 含 32 列仿真数据。请按文件实际约定填写来源与参数。

```python
from pathlib import Path
from deeptelecom.experiments import Experiment, Project, Workspace
from deeptelecom.experiments.learning import import_dataset
from deeptelecom.experiments.radio.replay import RadioLayout

layout = RadioLayout(
    domain="cir",
    order="increasing_delay",
    waveform_fs_hz=960000.0,
    gain_convention="absolute_voltage",
    delay_reference="transmit",
    source_type="simulation",
    carrier_phase="included",
)
e = Experiment().add("data", "dataset.features", asset="capture")
e.add("h", "channel.recorded").connect("data.features", "h.rows")
p = Project(experiments=[e])
ws = Workspace(Path("../local-radio-workspace"))
import_dataset(
    p,
    ws.directory(p.id),
    Path("capture.npz"),
    key="observation",
    asset_id="capture",
    origin="Local SISO simulation",
    role="observation",
    fs=12000.0,
    fc=3500000000.0,
    columns=layout.columns(16),
    quantity=layout.model_dump(),
)
ws.prepare(p, e.id)
revision = ws.save(p, 0)
run = ws.dispatch(dict(action="run", revision=revision))
```

资产的 `fs` 是每秒快照数，`RadioLayout.waveform_fs_hz` 是 IQ 采样率。资产摘要与原文件 SHA-256 均随运行归档。外部测量文件用 `measurement_unverified` 描述来源。文件导入、数值回放和完整性校验均不授予实测验证等级。绝对电压与经归一化的相对电压按原值应用。输入复增益须包含载波相位。额外滤波延迟用 `filter_delay_samples` 记录，回放保留这段延迟。

对 CSI，先用 `ifft(ifftshift(H))` 恢复一个周期内的离散 FIR。数据提供者需要确认时延未超出该周期，缺失的频点需显式处理。将 `h.cir` 接至 `channel.replay` 的 `cir` 端口，波形接到 `waveform`。令采样率为 $f_s$、快照率为 $f_h$，输入 IQ 的第零点对齐到指定首行 $r_0$。第 $n$ 个输出使用第 $r_0+\lfloor n f_h/f_s\rfloor$ 行 FIR 做完整线性卷积。每行只保持一个快照周期。无时间轴的单行记录视作静态。该近似保留跨符号干扰，未恢复快照之间未知的连续变化。

## 针孔相机

[遮挡示例](../examples/optical_world.json) 中的车辆同时挂载接收机、雷达散射体和可见几何体。场景中的长方体以底面中心定位。相机挂载物自身不参与遮挡。相机会看到其余所有声明了几何尺寸的物体，包括 `geometry.rf=false` 的纯视觉物体。仅声明外观类别不会创建光学几何。

相机原点随挂载物平移。偏移用东、北、天坐标下的米数表示。方位从东向北增加，仰角向上为正，滚转沿视线顺时针为正。相机坐标系向右、向下和向前的分量依次为 $X,Y,Z$。宽高 $W,H$ 和水平视场角 $\alpha$ 决定焦距 $f=W/(2\tan(\alpha/2))$。从零编号的像素中心对应以下投影。

$$
u=(W-1)/2+fX/Z,\qquad v=(H-1)/2+fY/Z.
$$

每个像素中心发出一条射线，求与各长方体三个轴向区间的交集。最近前表面遮挡远处表面。超出轴向裁剪范围时记为黑色。物体表面使用指定的归一化灰度辐亮度。读出端加入可选高斯噪声，再裁剪到 0 至 255 并量化。本模型忽略畸变、运动模糊、真实纹理和反射照明。[针孔模型](https://docs.opencv.org/4.x/d9/d0c/group__calib3d.html) 与 [射线和包围盒求交](https://www.pbr-book.org/4ed/Shapes/Basic_Shape_Interface)

`camera.time` 存放实际曝光时刻。首帧从 `offset_s` 开始，后续按传感器时钟采样，只使用已到达的最近几何更新。示例的几何步长为 50 ms，信道步长为 25 ms，相机首帧偏移 25 ms，相邻曝光相隔 100 ms。第六次曝光发生在 525 ms，使用 500 ms 的几何状态。

`camera.features` 只读像素，输出是否有高于阈值的像素、阈值以上的归一化总强度以及强度质心。质心按整幅图的宽高归一化。低于阈值时输出四个零。目标数量、身份、速度和深度均不提供给该节点。图像亮度取自仿真假设，不能替代标定的光学测量。

## 场景中的点散射

在 [双站实验](../examples/radio_echoes.json) 里，`scene.echo` 读取显式声明了 `radar.rcs_m2` 的非端点对象。每个目标只散射一次。发射端、接收端和目标在同一个几何时刻采样。设两段传播距离为 $R_T,R_R$，$D=R_T+R_R$。载波复电压增益和瞬时多普勒为

$$
h=\frac{\lambda\sqrt{\sigma}\,a_Ta_R}{(4\pi)^{3/2}R_TR_R}
10^{-(L_T+L_R)/20}\exp(-j2\pi f_cD/c),\qquad
f_D=-\frac{f_c}{c}(\dot R_T+\dot R_R).
$$

每一段用两端相对速度在该段方向上的投影计算距离变化率。$a_T,a_R$ 是朝向目标的远场阵列电压响应。截面 $\sigma$ 为常数，附加散射相位为零。此近似忽略传播期间的几何变化、互耦、多次散射与地面反射。启用反射或 RIS 耦合的场景会报错。单站复用发射孔径，假设收发理想隔离。双站接收机只监听，直达场按独立的 Friis 路径计算。[雷达方程](https://www.mathworks.com/help/radar/ug/radar-equation.html)

每条腿只测试 `geometry.rf=true` 的长方体，排除本腿两端自身的几何体。每个穿过的体积计一次。与面平行并沿面通过也计入，仅接触一个点不计。默认每段穿过 $n>0$ 个物体的损耗为 $\min(42,12+6n)$ dB。也可设置 `wall_loss_db` 为每个物体的假设损耗，或用 `opaque` 使被遮挡路径无效。气象损耗按各段长度叠加一次。示例中宽 1 cm 的移动屏障使单站往返损耗增加 36 dB，双站仅发射腿增加 18 dB。这是简化的未校准穿透模型。

`observed` 的第 0 列是连续波相干叠加后的复电压，模平方为 W。可指定 `noise_bandwidth_hz` 叠加独立热噪声。双站 `direct=reference` 把理想分离的直达参考放在第 1 列，`mixed` 将直达干扰混入第 0 列，`mixed_reference` 同时保留两者。参考信号保留实际传播时延和多普勒。若做[无源双站处理](https://www.mathworks.com/help/radar/ug/non-cooperative-bistatic-radar-IQ-Simulation-and-Processing.html)，相关峰表示相对于直达路径的距离差与频移差。

`paths` 是单位输入增益，不含发射功率或接收机噪声。用 `channel.track` 将它施加到实际波形，选择 `receiver=0` 或 `1`。帧间按最近几何的多普勒外推相位和时延，幅度、遮挡状态保持到下一次更新。慢时间多普勒混叠默认报错，显式选择 `sampling=snapshots` 允许欠采样快照。仅仿真和授权评估可读取 `paths` 和逐目标 `truth`，两者均不直接进入检测器。

### 互模糊函数与检测

`radar.ambiguity` 使用监视波形 $y$ 与相干参考 $x$。参考可以是单站发送波形或独立的双站直达观测。对每个非负延迟 $\ell$，按同一积分长度 $M=N-\ell_{\max}$ 计算

$$
A(\ell,k)=\frac{\sum_{n=0}^{M-1}w_n y_{n+\ell}x_n^*\exp(-j2\pi kn/N_{\rm FFT})}
{\sum_{n=0}^{M-1}w_n |x_n|^2}.
$$

其中 $w_n$ 为矩形窗或 Hann 窗。时延与频移分别为 $\tau=\ell/f_s$、$f_D=kf_s/N_{\rm FFT}$。单站坐标为 $c\tau/2$、$-cf_D/(2f_c)$。双站坐标为 $c\tau$、$-cf_D/f_c$，分别表示相对于直达路径的超额路程及变化率。两者都以路程增大为正。双站坐标无法单独确定目标到接收机的距离或真实速度。检测器仅读取两路 IQ 和搜索参数，`radar.labels` 单独计算用于匹配的几何真值。[互模糊函数](https://www.mathworks.com/help/phased/ref/ambgfun.html)

示例使用共线且对齐采样格的目标，便于独立解析核对。移除目标的 `radar` 组件可做空场对照。真实参考通道的噪声、杂波和直达泄漏都会影响旁瓣与虚警率。零噪声空场对照只能检查数据流，不能标定实际虚警率。

## 雷达与外部后端

单站点目标沿径向匀速运动，远离为正。接收时刻 $t$ 对应的反射距离为 $R=(R_0+vt)/(1+v/c)$。时延为 $2R/c$，电压幅度按 $\lambda\sqrt{\sigma}/[(4\pi)^{3/2}R^2]$ 缩放。连续包络使用线性时延插值，载波相位从同一时延计算。[雷达方程](https://www.mathworks.com/help/radar/ug/radar-equation.html)

`radar.range_doppler` 在可用频点按发送符号归一，沿频率做逆变换、沿慢时间做正变换。零填充只改变显示采样格。二维 CA-CFAR 排除保护单元和无法完整取训练窗的边缘。训练环分为上下两条横带及中间两条侧带，累加互不重叠的功率。每个窗口只涉及本块的后缀和下一块的前缀，避免用两个大累计值的差估计微弱背景。无噪声场景中仍可能存在浮点残差，极弱峰需要结合功率和噪声对照解释。对 $N$ 个独立指数功率训练样本，门限乘数为 $N(P_{fa}^{-1/N}-1)$。加窗、补零、空载波和非恒模符号可能使实际虚警率偏离名义值，应另跑无目标对照。峰值候选超出存储容量会报错。[OFDM 雷达](https://doi.org/10.1186/1687-1499-2013-207) 与 [CA-CFAR](https://www.mathworks.com/help/radar/ug/constant-false-alarm-rate-cfar-detection.html)

`matlab.lte` 需要获授权的本机 MATLAB 和 LTE Toolbox。Windows 默认启动独立 COM 实例，只运行随包提供的 A3-2 模板。可用本机环境变量 `DEEPTELECOM_MATLAB` 指定批处理程序。每路生成 10 ms、1.92 MHz 的完整波形，截取前缀后按原始复包络尺度进入实验。训练扩频按每个 IQ 样本插入一个编码块，延长了空口持续时间。双发双收链路假设同步、静态 FIR 和足够长的保护间隔。接收机从已知训练码估计信道。PUSCH 符号比较不含传输块译码。

`channel.sionna` 使用本机 Sionna RT 2.2.1、CPU 和 LLVM，要求静态场景与合成阵列。求解结果超出 FIR、路径或内存预算时必须调整配置。MATLAB 启动、许可证检查、原生 JIT 和场景加载会产生额外开销。预检失败时应修复依赖，不能替换波形或传播后端后沿用原实验名。

### 从安装包复现双发双收

使用带有 `rt` 可选依赖的 Python 3.12 环境。Windows 上应已安装获授权的 MATLAB 与 LTE Toolbox。默认路径需要注册 `Matlab.Application.Single` 并能运行随包的 PowerShell 脚本。使用批处理时可将 `DEEPTELECOM_MATLAB` 指向本机可执行文件。若 LLVM 动态库不在 Python 可执行文件同目录，应将 `DRJIT_LIBLLVM_PATH` 指向本机匹配的 LLVM-C.dll。以下命令可在仓库之外的可写目录执行。

```powershell
$example = python -I -c "import sys, pathlib; print(pathlib.Path(sys.prefix) / 'share/deeptelecom/examples/radio_lte_sionna.json')"
python -I -m deeptelecom experiment validate $example
python -I -m deeptelecom experiment run $example --out ./lte-check --force
```

示例使用室外自由空间、两部独立发射机和两部接收机。每条链路都有独立的时延和复增益。每部接收机利用训练码恢复两路信号。不同的场景、导频种子、噪声种子或归一化会改变指标。不要直接比较不同约定下的 NMSE。

| 比较项 | 原 `SignalConfig` 信号流程 | 新实验图 |
| --- | --- | --- |
| 链路数 | 静态单端口，1 至 4 个发射端、1 至 8 个接收端 | `channel.sionna` 按 SDK 与预算构造多链路矩阵，`channel.link` 按端口选取。示例中的 `signal.spread`、`signal.mix`、`signal.recover` 专用于双源和双接收机 |
| 输入尺度 | 每路当前 IQ 前缀先归一为单位 RMS，再按发射功率缩放至 $\sqrt{\mathrm{mW}}$ | 保留 MATLAB 原始复包络，`signal.mix` 使用单位激励通道增益，不隐式施加发射功率 |
| 采样数与导频 | 载荷 8 至 8192 个采样点，导频 16 至 1024 个码片且为二的幂。运行前另查训练和内存预算 | A3-2 截取 138 至 19200 个采样点。扩频长度为 2 至 8192 的二次幂，并受保护间隔、可辨识性和总采样数约束 |
| 带宽 | 旧 LTE 工作流以 1.4 MHz 标记 LTE 信号带宽 | LTE 标称带宽 1.4 MHz。扩频后按完整的 1.92 MHz 码片采样带宽校验信道 |
| FIR 与采集窗 | 核心抽头按求解支持域保存，接收数组保留卷积尾 | 矩阵末尾补零到声明的时延上限。双发双收混合保留与发送记录等长的采集窗，保护间隔须覆盖声明的 FIR 支持域 |
| 频域 | `fir_cfr` 已去除 sinc 滤波器的公共整数延迟 | `channel.cfr` 返回实际离散滤波器的频响。对齐原约定时乘 $\exp(j2\pi f\,d/f_s)$，$d$ 取 `filter_delay_samples`。`channel.sionna.cfr` 直接来自连续路径时延，不作此校正 |

## 独立对照命令

在已配置开发依赖的环境执行。第二条命令还需要 RT 运行时。MATLAB 示例须在具备本地许可的环境单独执行。

```powershell
$tests = (Get-ChildItem tests -File -Filter 'test_radio_graph*.py').FullName
python -m pytest -q $tests tests/test_experiment_optics.py -m "not rt"
python -m pytest -q $tests -m rt
python -m deeptelecom experiment validate examples/radio_lte_sionna.json
python -m deeptelecom experiment run examples/radio_lte_sionna.json --out $out --force
```

测试覆盖独立 DFT、时域分数时延、前缀不足、移动时钟、配对导频、统计分布、标准功率与角度、逐抽头卷积、CFAR 及真实 CPU RT 的 Friis 和阵列对照。未安装可选后端时应单独核实跳过项。
