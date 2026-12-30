import { fieldText, term } from './researchLabels'

// Match the SDK's published messages. Unrecognised snapshots, IDs and raw logs stay intact.
const messages: Record<string, string> = {
  'Checking shared LTE paths': '正在核对当前场景的收发路径',
  'Recovering IQ from shared channel paths': '正在从当前场景的传播路径恢复 IQ',
  'Two noiseless phase pilots identify the aggregate RIS channel. Coverage is the share of track frames above the power threshold.':
    '采用两组无噪声相位导频估计 RIS 等效信道。轨迹覆盖率是接收功率达到门限的帧占比。',
  'Serving power only. The grid excludes RIS and cochannel interference.':
    '覆盖图仅计算服务站功率，未计入 RIS 和同频干扰。',
  'Each trace treats that station as the desired signal and all others as interference. Undetected frames are omitted.':
    '每条曲线以该站为有用信号，其余站为干扰。未检出信号的帧略去。',
  'A scalar, far-field TX array weights the first departure direction of each path at the carrier. The receiver is isotropic. Paths and RIS commands stay fixed.':
    '采用标量远场发射阵列，在载频处按各径初始出射方向加权。接收端各向同性，路径与 RIS 指令固定。',
  'Constant offset fitted on the first two thirds of supplied rows. Input provenance has not been verified.':
    '按输入数据前 2/3 拟合常量偏置。输入数据来源未经独立核实。',
  'Reciprocal point scatterer. The serving BS illuminates the active receiver. The spectrum shows the monostatic return.':
    '采用互易点散射体模型，服务站照射当前接收端。时频谱显示单站回波。',
  'Doppler may alias. Shorten duration or increase the frame count.':
    '多普勒可能混叠。可缩短时长或增加帧数。',
  'The target is stationary. Add waypoints for a moving target.': '目标当前静止。添加航点可模拟运动。',
  'A fixed-channel transmit-power sweep. The archived scene stores the exact propagation inputs.':
    '在固定信道上扫描发射功率。归档的场景保留完整传播参数。',
  'Common phase offsets preserve quantization. Selection maximizes mean serving power over this track.':
    '公共相位偏置遵循面板量化约束，以整条轨迹平均服务站接收功率最大为目标。',
  'No visible two-leg path to the serving station. Check the panel orientation and line of sight.':
    '未找到服务站经面板抵达终端的可见路径，请检查面板朝向与遮挡。',
  'Per-segment rain attenuation on the strongest non-RIS path. Total power includes all enabled paths.':
    '最强非 RIS 路径的雨衰按段计算。总接收功率包括所有启用的路径。',
  'The selected channel is frozen during the coded frame. Doppler evolution is omitted.':
    '编码帧内使用首帧静态信道，未考虑多普勒变化。',
  'MATLAB LTE Toolbox A3-2 prefixes use unit RMS and scene transmit powers. AWGN uses the scene noise density at the IQ sample rate.':
    'MATLAB LTE Toolbox 生成的 A3-2 波形前缀按单位 RMS 归一化，使用场景发射功率。高斯白噪声按场景噪声密度和 IQ 采样率计算。',
  'Only the spread stream is recovered with known timing and pilots. Raw IQ is archived separately. No LTE bit decoding or field validation.':
    '仅在时序和导频已知时恢复扩频信号。原始 IQ 单独归档。未进行 LTE 比特译码或外场验证。',
  'Sionna synthetic transmit array and a single isotropic receiver at 10 m.':
    'Sionna 采用合成发射阵列，在 10 m 处设置一个各向同性接收机。',
  'Source geometry is unchanged. Radio materials and base station placements are simulation inputs.':
    '原始几何未变。无线电材料参数和基站位置均为仿真输入。',
  'The receiver uses known timing, pilots and spreading codes. EVM measures IQ recovery, not LTE decoding or over-the-air performance.':
    '接收机已知时序、导频和扩频码。EVM 仅衡量 IQ 恢复误差，未评估 LTE 译码或空口性能。',
  'The farthest receiver defines the summary. Gas, rain and liquid water use the SDK ITU models.':
    '摘要采用最远接收机的数据。气体、降雨和液态水衰减均采用 SDK 的 ITU 模型。',
  'Radio materials and BS placements are simulation inputs. Additional BS coordinates in a local profile are hypothetical sites.':
    '无线电材料参数和基站位置均为仿真输入。本地配置中增设的基站为假设站点。',
  'Power omits undetected links. The 3D overlay draws at most the 500 strongest paths.':
    '功率图省略未检出的链路。三维视图最多显示最强的 500 条路径。',
  'Munich uses the SDK city material reference and planar ground checks.':
    '慕尼黑场景采用 SDK 的城市材料参考参数，并检查平面地面模型。',
  'The material override subdivides the Munich ground plane into 8192 triangles in a private solver copy.':
    '替换材料时，求解器在本地副本中将慕尼黑场景的地面细分为 8192 个三角面。',
  'Service change is +1 for gained coverage, 0 for unchanged and −1 for lost coverage. Blank power cells have no finite field or valid probe. Differences need two finite levels.':
    '新增覆盖记为 +1，覆盖不变记为 0，失去覆盖记为 −1。场值非有限或采样点无效时留白。仅在两组功率均有限时计算差值。',
  'CSI uses 48 noiseless binary commands for fitting and 16 unseen commands for evaluation. The 4 × 4 control groups span the full simulated aperture.':
    'CSI 拟合使用 48 条无噪声二值指令，另用 16 条未参与拟合的指令评估。4 × 4 个控制组覆盖整个仿真孔径。',
  'Maps show each station’s peak-relative magnitude. Each band keeps the strongest of four FFT bins at their centre frequency. Non-finite cells are blank.':
    '各站幅度均相对本站峰值显示。每 4 个 FFT 频点取最大值，标在频带中心。非有限值留白。',
  'Echo power is averaged over four samples per plot point. STFT uses a 256-sample Hann window, a 64-sample hop and a 512-point FFT.':
    '回波功率每 4 个样本取一次平均。STFT 使用 256 点汉宁窗、64 点步长和 512 点 FFT。',
  'Free-space point scattering with atmospheric attenuation. Uncalibrated rotor and body weights. No clutter, noise or inter-site reflections.':
    '采用考虑大气衰减的自由空间点散射模型。旋翼和机体权重未经校准，未计入杂波、噪声或站间反射。',
  'Sionna RT adds synthetic ground and wall reflections to the moving downlink.':
    '移动下行链路通过 Sionna RT 加入合成地面和墙面的反射。',
  'The joint_isac preset uses analytic propagation and two UE ports.':
    'joint_isac 预设采用解析传播模型和两个 UE 端口。',
  'Maps show the first port pair and the first station’s monostatic STFT. Each band keeps the peak-relative maximum across four FFT bins. Non-finite values are blank.':
    '图中显示首对端口的信道和首站的单站 STFT。每 4 个 FFT 频点取相对峰值的最大幅度，非有限值留白。',
  'Echo power is averaged over four samples per plotted point. Simulated rotor weights and QPSK pilots do not establish field accuracy.':
    '回波功率每 4 个样本取一次平均。仿真旋翼权重和 QPSK 导频无法证明外场精度。',
  'Uniform exposure along each line of sight. The reference disables all weather terms.':
    '每条直达路径沿线的气象条件均匀。参考组关闭所有气象项。',
  'EVM link order is RX 1 / TX 1, RX 1 / TX 2, RX 2 / TX 1, RX 2 / TX 2.':
    'EVM 的链路顺序为 RX 1 / TX 1、RX 1 / TX 2、RX 2 / TX 1、RX 2 / TX 2。',
  'EVM measures simulated IQ recovery with known timing, pilots and spreading codes. LTE decoding and over-the-air performance remain untested.':
    'EVM 衡量已知时序、导频和扩频码时的仿真 IQ 恢复误差。尚未测试 LTE 译码与空口性能。',
  'Sionna uses a synthetic plane-wave array with one isotropic receiver at 10 m.':
    'Sionna 采用平面波合成阵列模型，在 10 m 处设置一个各向同性接收机。',
  'Pattern cuts use coherent broadside weights with unit total input power. Nulls are clipped at −100 dBi.':
    '方向图切面采用正向相干加权，总输入功率归一化为 1。零陷显示下限为 −100 dBi。',
  'All transfer predictions are extrapolations.': '全部迁移预测均为外推。',
  'No supported test sites for intervals. Transfer scores are diagnostic.':
    '没有适合评估区间覆盖率的测试站点。迁移得分仅供诊断。',
  'This measured comparison does not validate the Studio scene or its radio models.':
    '这组实测对照不能验证 Studio 场景或其无线传播模型。',
  'The preview shows a clean input window. The original complex traces and clocks are in corpus/. The test feature archive excludes future values.':
    '预览显示无噪声输入窗口。原始复数序列和采样时钟保存在 corpus/ 中。测试特征文件排除了未来值。',
  'The deployment check was denied. Physical validation remains unvalidated.':
    '部署用途未获准。物理验证尚未完成。',
  'Each frame shows the maximum coherent power across links, ports and frequencies. Peaks may occur on different links.':
    '每帧显示所有链路、端口和频点中的最大相干功率。不同帧的峰值可能来自不同链路。',
  'The spectrum shows the maximum over time in each Doppler bin, relative to the station peak.':
    '频谱显示各多普勒频点在所有时刻的最大幅度，以本站峰值为参考。',
  'No independent hardware evidence, calibration grade or deployment approval':
    '缺少独立硬件证据、校准等级或部署批准',
  'Simulation data present for all requested arms': '所有实验分支均有对应的仿真数据',
  'Known spreading codes, timing and identifiable training at every receiver. No blind separation claim':
    '扩频码和时序已知，各接收机的训练信号均可辨识。未验证盲分离',
  'Finite spectrum available for inspection, including silent or unmodulated traces':
    '可查看数值有限的频谱，其中可能包含静默或未调制的序列',
  'Static unspread and coded IQ streams, including per-station contributions and noise':
    '静态未扩频和编码 IQ 流，包括各站贡献与噪声',
  'Every receiver passed the delayed pilot design rank check': '所有接收机均通过时延导频设计矩阵的秩检查',
  'Every sampled matrix across all simultaneous BS columns has full column rank':
    '所有采样矩阵在同时发射的基站列上均满列秩',
  'Each isolated BS matrix is full column rank. Other simultaneous BS signals are excluded':
    '各独立基站矩阵均满列秩，未计入其他基站的同时发射信号',
  'Joint grid with perfect CSI and full column rank across all BS streams':
    '联合网格假设 CSI 完全已知，所有基站信号流组成的矩阵满列秩',
  'Joint grid with perfect CSI, full-rank desired links and known noise. With no noise all streams are separable':
    '联合网格假设 CSI 和噪声已知，目标链路满秩。无噪声时各路信号均可分离',
  'At least one observed trace has dynamic blade scattering distinct from locked rotors':
    '至少一条观测序列的动态桨叶散射有别于锁定旋翼时的结果',
  'Sampled links only, including undetected power. No spatial extrapolation':
    '仅限采样链路，包括未检出功率的情况，不做空间外推',
  'A spectrum alone cannot establish a dynamic rotating-blade contribution':
    '仅凭频谱无法确认动态旋翼的贡献',
  'Required channel rank, known variance, receiver grid or resource conditions not met':
    '信道秩、已知方差、接收网格或资源条件不满足要求',
  'Unknown purpose or required data missing in one or more arms': '用途未知，或部分实验分支缺少所需数据',
  'One held-out simulated flight at two rain rates. These conditions share a trajectory.':
    '对同一次留出的仿真飞行设置两种雨强，保持轨迹一致。',
  'Plots show up to the first 1,000 samples. See tensors.json for every shape and dtype.':
    '图表最多显示前 1,000 个样本。各张量的形状和数据类型见 tensors.json。',
  'This run checks simulated data integrity. Physical validation remains unvalidated.':
    '本次运行检查仿真数据完整性，尚未完成物理验证。',
  'Analytic preview · Friis propagation. Each crossed building adds 18 dB for the first and 6 dB thereafter, capped at 42 dB.':
    '解析预览采用 Friis 模型。首栋遮挡建筑增加 18 dB 损耗，之后每栋增加 6 dB，上限为 42 dB。',
  'First-order ground, roof and wall reflections use a −0.5 field coefficient.':
    '地面、屋顶和墙面的一阶反射使用 −0.5 的场反射系数。',
  'Coverage was not requested for this analysis.': '本次分析未请求覆盖计算。',
  'RIS · SDK scalar fields focused per frame, with centre visibility and one delay per panel. Doppler excludes control switching.':
    'RIS 逐帧聚焦 SDK 标量场。每块面板按中心可见性判定并计一个时延。多普勒不含控制切换效应。',
  'Coverage · Serving station direct-path estimate at 1.5 m with a 1 m distance floor. Blockage loss is 18 dB, plus 6 dB per extra building up to 42 dB. No bounces or RIS.':
    '覆盖图按 1.5 m 高度估算服务站直达径，距离下限 1 m。首栋建筑遮挡损耗为 18 dB，之后每栋增加 6 dB，上限 42 dB。不计反射或 RIS。',
  'SINR · 65 tones, fully loaded cochannel stations, 290 K and receiver noise figure. Doppler follows the strongest tap. Missing power is displayed at −300 dB.':
    'SINR 按 65 个频点、同频站满载、290 K 和接收机噪声系数计算。多普勒跟随最强径。未检出时功率占位值为 −300 dB。',
  'Simulation only. No field validation.': '结果仅来自仿真，未经外场验证。',
  'Reference and weather branches': '参考组与气象组',
  'Friis · 0.01 dB tolerance': 'Friis 公式，容差 0.01 dB',
  'Full aperture, 16 control groups': '全孔径，16 个控制组',
  bitwise_equal: '逐位一致',
  'bitwise_equal, bitwise_equal': '两组均逐位一致',

  'Validating scene and radio parameters': '正在检查场景与无线电参数',
  'Initializing worker': '正在初始化求解进程',
  'Checking GPU availability': '正在检查本机 GPU 是否可用',
  'Preflighting Sionna RT on CPU': '正在预检 CPU 版 Sionna RT',
  'Preflighting Sionna RT on GPU': '正在预检 GPU 版 Sionna RT',
  'Restored verified complex paths and frequency response': '已恢复核验过的复数路径和频率响应',
  'Sionna CPU · Cached paths and link budget': 'Sionna CPU · 复用缓存路径并计算链路预算',
  'Sionna CPU · City ray tracing': 'Sionna CPU · 城市射线追踪',
  'GPU ray tracing. Cross-device equivalence is unvalidated. Scalar controls and channel reductions run on CPU.':
    '射线追踪在 GPU 上运行，跨设备等价性尚未验证。标量控制和信道归约在 CPU 上运行。',
  'Preflighting Sionna RT and tracing the local scene on CPU': '正在预检 Sionna RT 并在 CPU 上追踪本机场景',
  'Computing direct and image paths on CPU': '正在用 CPU 计算直达径与镜像路径',
  'Channel and coverage ready': '信道与覆盖计算完成',
  'Validating inputs': '正在检查输入',
  'Configuring array ports, polarization and bearing': '正在设置阵列端口、极化与方位角',
  'Solving the native synthetic-array MIMO channel': '正在求解合成阵列 MIMO 信道',
  'Evaluating element field and normalized broadside weights': '正在计算单元场与归一化正向权重',
  'Checking six local OSF measurement tables': '正在核对本机的六份 OSF 实测数据表',
  'Pooling signed power residuals and recording out-of-support cases':
    '正在汇总功率残差并记录超出训练范围的样本',
  'Importing local geographic geometry and radio materials': '正在导入本地场景几何与无线电材料',
  'Reading interaction vertices, power and delay': '正在读取路径交互点、功率与时延',
  'Preparing material layers for the 3D viewport': '正在为三维视图准备材料图层',
  'Checking flight geometry, splits and clocks': '正在核对飞行几何、数据划分与时钟',
  'Verifying the corpus index, native arrays and shard receipts': '正在核对数据集索引、原始数组与分片回执',
  'Exporting causal features and checking the selected sample': '正在导出因果特征并检查选定样本',
  'Checking the shared channel and radar clock': '正在核对信道与雷达的共用时钟',
  'Generating downlink, QPSK grids and multistatic echoes': '正在生成下行信道、QPSK 网格与多站回波',
  'Verifying the exported tensors and replaying channel equations': '正在校验导出张量并复算信道方程',
  'Checking monostatic diagonals and cross-station echoes': '正在核对单站对角项与跨站回波',
  'Replaying the rainy batch entry from its saved configuration': '正在用已保存的配置重放雨天任务',
  'Building paired dry and rainy flights': '正在生成同轨迹的无雨与有雨飞行样本',
  'Recomputing both test conditions with the SDK batch runner': '正在用 SDK 批量复算两组测试条件',
  'Fitting causal predictors and scoring held-out echoes': '正在拟合因果预测器并对留出回波评分',
  'Refitting all baselines and checking every prediction': '正在重新拟合基线并核对每条预测',
  'Writing the run report': '正在写入运行报告',
  'Checking panel geometry and reference link': '正在核对面板几何与参考链路',
  'Searching seven focus commands and optimizing the carrier': '正在搜索 7 条聚焦指令并优化载频',
  'Comparing panel-off and selected coverage on the same grid':
    '正在同一网格上比较关闭面板与当前方案的覆盖',
  'Fitting synthetic CSI and replaying held-out phase commands': '正在拟合合成 CSI 并重放留出相位指令',
  'Checking the CPU ray tracing backend': '正在检查 CPU 射线追踪后端',
  'Generating SDK QPSK waveforms': '正在生成 SDK QPSK 波形',
  'Preparing static LTE receiver links': '正在求解接收站的静态信道',
  'Combining synchronized receiver IQ': '正在对同步接收 IQ 做空间合并',
  'Resolving data symbols and error vectors': '正在提取数据符号并计算误差向量',
  'The SDK generates independent symbol-rate QPSK sequences at 1.92 MS/s.':
    'SDK 独立生成两路 QPSK 序列，采样率为 1.92 MS/s，每个符号一个采样点。',
  'MATLAB LTE A3-2 · Munich · Sionna RT': 'MATLAB LTE A3-2 · 慕尼黑 · Sionna RT',
  'MATLAB LTE Toolbox · generating two A3-2 uplinks': 'MATLAB LTE Toolbox · 正在生成两路 A3-2 上行波形',
  'Sionna RT · Munich · propagating and recovering IQ': 'Sionna RT · 慕尼黑 · 正在仿真 IQ 传播与恢复',
  'Reopening IQ tensors and matching the signal receipt': '正在回读 IQ 张量并核对信号回执',
  'Checking flight speed, clearance and Doppler sampling': '正在检查飞行速度、净空与多普勒采样',
  'Solving the body and rotor fields at two independent stations': '正在计算两个独立站点的机体与旋翼散射场',
  'Verifying the exported trajectory, weather and complex echo': '正在校验导出的轨迹、气象条件与复数回波',
  'Reading the two-sided Hann spectrogram': '正在读取汉宁窗双边时频谱',
  'Preparing an outdoor line-of-sight range sweep': '正在准备室外视距路径的距离扫描',
  'Tracing the weather-off reference in Sionna': '正在用 Sionna 追踪关闭气象效应的参考路径',
  'Applying atmospheric losses to the verified paths': '正在对已校验的路径施加大气衰减',
  'Reading received powers in dBm': '正在读取接收功率 (dBm)',
  'Checking the SDK configuration and CPU backend': '正在检查 SDK 配置与 CPU 后端',
  'Verifying the SDK output and its receipt': '正在核对 SDK 输出与回执',
  'Reading native tensors with the pinned SDK reader': '正在用指定版本的 SDK 读取原始张量',
  'Applying quantized surface controls': '正在应用量化的表面控制指令',
  'Combining complex paths and computing cochannel interference': '正在合成复数路径并计算同频干扰',
  'Sampling outdoor coverage at 1.5 m': '正在采样 1.5 m 高度的室外覆盖',
}

// Only translate known sentence patterns. Captures keep the run's exact numbers, units and identifiers.
const templates: [RegExp, string][] = [
  [/^(\S+) dBi, constant total input power$/, '$1 dBi，总输入功率恒定'],
  [/^(\d+) resolved source links$/, '已分离 $1 条源链路'],
  [/^max EVM (\S+)$/, '最大 EVM 为 $1'],
  [
    /^(\d+) of (\d+) supported sites met the (\S+) interval target\.$/,
    '训练范围内的 $2 个站点中，$1 个达到了 $3 的区间目标。',
  ],
  [
    /^MATLAB LTE Toolbox A3-2, (\d+) ms per waveform\. New payloads at each seed\.$/,
    'MATLAB LTE Toolbox A3-2，每段波形 $1 ms。不同随机种子对应不同载荷。',
  ],
  [/^Sionna RT · Grid probes ([\d–]+) of (\d+)$/, 'Sionna RT · 网格采样点 $1 / $2'],
  [/^Sionna RT · Frames ([\d–]+) of (\d+)$/, 'Sionna RT · 帧 $1 / $2'],
  [/^(.+) · (\d+) PLY meshes\. Material classes: (.+)\.$/, '$1 · $2 个 PLY 网格。材料类别为 $3。'],
  [
    /^Codeword (\d+) maximizes the weakest of seven receivers\. Carrier optimization targets only the reference receiver\.$/,
    '码字 $1 使 7 个接收机中的最低功率最大。载频优化仅针对参考接收机。',
  ],
  [
    /^(\S+) ms at (\S+) kHz\. (?:Line charts|Charts) use the west station\. The archive contains both stations and the full complex STFT\.$/,
    '采样时长 $1 ms，采样率 $2 kHz。曲线采用西站数据。归档包含两站数据和完整复数 STFT。',
  ],
  [
    /^(\d+) arrays share (\d+) downlink frames and (\d+) radar samples\. The multistatic axes are receiving station, then transmitting station\.$/,
    '$1 个数组共用 $2 帧下行数据和 $3 个雷达采样点。多站数据依次按接收站、发射站排列。',
  ],
  [
    /^MATLAB LTE Toolbox A3-2, (\d+) ms per waveform\. Each (\d+)-sample prefix is normalized to unit RMS before recovery\. Plots show the first (\d+) samples\.$/,
    'MATLAB LTE Toolbox A3-2，每段波形 $1 ms。恢复前取各段的前 $2 个采样点，将 RMS 归一化为 1。图中显示前 $3 个采样点。',
  ],
  [
    /^The 2D²\/λ distance is (\S+) m for a (\S+) m aperture\. The receiver lies at or beyond this estimate\.$/,
    '孔径 $2 m，按 2D²/λ 估算的远场边界为 $1 m。接收机位于边界上或更远处。',
  ],
  [
    /^The 2D²\/λ distance is (\S+) m for a (\S+) m aperture\. The receiver is inside this estimate\. Near-field curvature is omitted\.$/,
    '孔径 $2 m，按 2D²/λ 估算的远场边界为 $1 m。接收机位于边界以内，模型未考虑近场波前曲率。',
  ],
  [
    /^OSF T9EDP · Perdomo-Reyes, Galvan-Tejada and Meneses-Viveros\. (\d+) held-out indoor 3\.5 GHz readings\. Both heights share each site split\.$/,
    'OSF T9EDP · Perdomo-Reyes、Galvan-Tejada 和 Meneses-Viveros。留出 $1 条室内 3.5 GHz 读数。同一站点的两个高度划入同一分区。',
  ],
  [
    /^Scores include (\d+) readings outside training support\. Power calibration fits separate height offsets and shared obstacle losses\.$/,
    '评分包含 $1 条超出训练范围的读数。功率校准按高度分别拟合偏置，共用遮挡损耗。',
  ],
  [
    /^Among (\d+) in-range rows, obstacle and power calibration RMSE were (\S+) and (\S+) dB\.$/,
    '在训练范围内的 $1 条读数中，遮挡模型与功率校准模型的 RMSE 分别为 $2 和 $3 dB。',
  ],
  [
    /^Intervals covered (\d+) of (\d+) sites \((\S+), target ([\d.]+%)\)\.$/,
    '区间覆盖了 $2 个站点中的 $1 个，覆盖率 $3，目标 $4。',
  ],
  [
    /^(\d+) simulated flights per split\. Each flight belongs to one split\.$/,
    '每个分区含 $1 次仿真飞行。每次飞行只属于一个分区。',
  ],
  [/^(.+) · (\S+) dB observation SNR\. Lower NMSE is better\.$/, '$1 · 观测 SNR 为 $2 dB。NMSE 越小越好。'],
  [
    /^(deeptelecom-\S+) · CPU\. Native tensors retain their original units and complex values\.$/,
    '$1 · CPU。原始张量保留原单位和复数值。',
  ],
  [
    /^Sionna RT · (CPU|GPU) · ([\d,]+) samples per station, depth (\d+)\. Synthetic slabs and ground\. No transmission or diffraction\.$/,
    'Sionna RT · $1 · 每站采样 $2 次，追踪深度 $3。采用合成楼体和地面，不计透射与绕射。',
  ],
  [/^(.+) has no unobstructed front-side serving link\.$/, '$1 正面与服务站之间没有无遮挡链路。'],
  [
    /^No serving signal at (\d+) of (\d+) frames\. Disconnected frames use a −300 dB display floor and a zero Doppler placeholder\.$/,
    '共 $2 帧，其中 $1 帧未检出服务站信号。这些帧采用 −300 dB 的显示下限，多普勒以 0 占位。',
  ],
  [/^Sionna CPU · (\d+) base stations × (\d+) receivers$/, 'Sionna CPU · $1 个基站 × $2 个接收机'],
  [
    /^Validating city inputs · (\d+) base stations × (\d+) receivers$/,
    '正在检查城市场景输入 · $1 个基站 × $2 个接收机',
  ],
  [/^Fitting and replaying (.+) holdout$/, '正在拟合并重放 $1 的留出实验'],
  [/^Simulating (\d+) flights$/, '正在仿真 $1 次飞行'],
  [/^Running (deeptelecom-\S+)$/, '正在运行 $1'],
  [
    /^(\d+) → (\d+) ground triangles · same bounds, height and material$/,
    '地面三角面数 $1 → $2，范围、高度及材料均不变',
  ],
  [/^(\d+) mesh objects · (\d+) materials$/, '$1 个网格对象 · $2 种材料'],
  [/^(\d+) paths across (\d+) detected links$/, '检测到 $2 条链路，共 $1 条路径'],
  [/^(\d+) links, (\S+) dB at (\S+) m$/, '$1 条链路，在 $3 m 处为 $2 dB'],
  [
    /^Expected (\S+), solved (\S+) dBi at constant input power$/,
    '输入功率恒定时，预期 $1 dBi，求解值 $2 dBi',
  ],
  [/^Predicted \|h\| (\S+), solved (\S+)$/, '|h| 预测值 $1，求解值 $2'],
  [/^Expected (\S+), solved (\S+)$/, '预期 $1，求解值 $2'],
  [/^(\d+) locations$/, '$1 个位置'],
  [/^(\d+) cells, (\d+) possible states$/, '$1 个单元，$2 种可用状态'],
  [/^(\d+) finite power pairs$/, '$1 对有限功率值'],
  [/^(\d+) planned, (\d+) rejected, state restored$/, '已规划 $1 项，拒绝 $2 项，状态已恢复'],
  [/^(\d+) complex arrays out of (\d+)$/, '共 $2 个数组，其中 $1 个复数数组'],
  [/^(\d+) verified shards$/, '已校验 $1 个分片'],
  [/^(\d+) held-out predictions$/, '$1 条留出集预测'],
  [/^(\d+) files$/, '$1 个文件'],
  [/^(\d+) test windows$/, '$1 个测试窗口'],
  [/^(\d+) retained 3\.5 GHz CW readings$/, '保留 $1 条 3.5 GHz 连续波读数'],
  [/^(\d+) fit, (\d+) interval, (\d+) test, (\d+) guard$/, '拟合 $1，区间校准 $2，测试 $3，隔离区 $4'],
  [/^(\d+) of (\d+) held-out rows within training support$/, '$2 条留出读数中有 $1 条在训练范围内'],
  [/^(\d+) common test rows$/, '$1 条共同测试读数'],
  [/^(\d+) specular paths$/, '$1 条镜面路径'],
  [/^(\S+) ns at frame zero$/, '第 0 帧为 $1 ns'],
  [/^(\d+) recorded ray solves$/, '记录了 $1 次射线求解'],
  [/^(\d+) × (\d+) at (\S+) Hz$/, '$1 × $2，采样率 $3 Hz'],
  [/^MAT prefix RMS (.+)$/, 'MAT 前缀 RMS $1'],
  [/^max EVM (\S+) across (\d+) links$/, '$2 条链路中最大 EVM 为 $1'],
  [/^(\d+) samples per site$/, '每站 $1 个采样点'],
  [
    /^Coverage · Sionna RT at 1\.5 m\. (\d+) of (\d+) outdoor probes received (.+)\. Grid pitch (\S+) m\. Serving power in dBm averaged over (\d+) tones with LOS and specular depth (\d+)\. No RIS or interference\. Probes require (\S+) m building clearance\. (\d+) outdoor cells were too close to a surface\. Other blanks are indoors, within one wavelength of the station or undetected\. One point per cell\. Finite ray sampling may miss reflections\.$/,
    '覆盖图采用 Sionna RT 在 1.5 m 高度计算。$2 个室外采样点中有 $1 个收到 $3 的信号。网格间距 $4 m。服务站功率在 $5 个频点上取平均，以 dBm 表示，计入直达径及深度为 $6 的镜面反射，不计 RIS 和干扰。采样点距建筑物至少 $7 m，有 $8 个室外单元过于靠近表面。其余空白位于室内、距基站不足一个波长或未检出信号。每格采样一次，有限的射线采样可能遗漏反射。',
  ],
]

export function message(zh: boolean, text: string): string {
  if (!zh) return text
  if (Object.hasOwn(messages, text)) return messages[text]
  if (text.startsWith('The serving link '))
    return text.replace(/^The serving link (.*) was unchanged by scheduling\.$/, '调度未更改服务链路 $1。')
  if (text.startsWith('2D²/λ'))
    return text.replace(
      / m\. (\d+) first segments fall inside this estimate\. Near-field curvature is omitted\.$/,
      ' m。$1 条首段小于该距离，未考虑近场曲率。',
    )
  if (text.endsWith(' serving path samples.'))
    return text.replace('analytic', '解析').replace(' serving path samples.', ' 个服务站路径采样。')
  if (text.startsWith('Frame 0 ·')) return text.replace('Frame 0', '首帧').replace('analytic', '解析')
  const ris = text.match(
    /^One (\w+) program across (\d+) probes\. Coverage above (\S+) dBm changed from (\S+) to (\S+)\.$/,
  )
  if (ris)
    return (
      ris[2] +
      ' 个采样点共用一组' +
      fieldText(true, 'control', ris[1]) +
      '指令。超过 ' +
      ris[3] +
      ' dBm 的覆盖率由 ' +
      ris[4] +
      ' 变为 ' +
      ris[5] +
      '。'
    )
  const weather = text.match(
    /^The farthest receiver defines the summary\. Gaseous attenuation is (enabled|disabled)\. The SDK ITU models use (\S+) mm\/h rain and (\S+) g\/m³ liquid water\.$/,
  )
  if (weather)
    return (
      '摘要采用最远接收机的数据。气体衰减已' +
      (weather[1] === 'enabled' ? '开启' : '关闭') +
      '。SDK 的 ITU 模型采用 ' +
      weather[2] +
      ' mm/h 的降雨率和 ' +
      weather[3] +
      ' g/m³ 的液态水含量。'
    )
  const replay = text.match(/^Rainy replay verdict — (.+)\. See report\.md for scores and run digests\.$/)
  if (replay) return '雨天重放结果为' + message(true, replay[1]) + '。评分与运行摘要见 report.md。'
  for (const [pattern, replacement] of templates)
    if (pattern.test(text)) return text.replace(pattern, replacement)
  return term(true, text)
}
