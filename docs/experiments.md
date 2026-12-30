# 在 Studio 建立可重放的实验

一个 Project 可以保存多个 Experiment、场景、数据集、模型、算法和实验组。纯信号实验无需场景。项目 JSON 记录实验定义，大数组和运行回执保存在本地工作区。数据文件按内容引用，工程修订和运行编号各自独立。

## 第一次运行

桌面端进入「实验 → 节点编辑器」，从「示例」打开 OFDM 工程，点击验证。选中噪声节点，把信噪比从 12 dB 调到 4 dB，再点击运行。在「分析」读出 BER 的比特错误数和总数，查看 EVM 和频谱。普通重跑会复用依赖和环境一致的结果。选择「运行」下拉菜单中的强制重算可跳过缓存。选择节点后可只运行它和依赖的上游。

在已安装 SDK 的 Python 3.12 环境中，以下 PowerShell 命令完成一次独立运行。每次使用新的输出目录。

```powershell
python -m deeptelecom experiment examples
python -m deeptelecom experiment examples --id ofdm --out ofdm.json
python -m deeptelecom experiment preflight ofdm.json --workspace work
$r = python -m deeptelecom experiment run ofdm.json --out trial | ConvertFrom-Json
python -m deeptelecom experiment query $r.folder ber.metrics
python -m deeptelecom experiment verify $r.folder --sha256 $r.sha256
python -m deeptelecom experiment reproduce $r.folder --out repeat
```

`validate` 只预览。`preflight` 还在 `work/checks/<checkId>` 记录本次输入、依赖检查和预算或拒绝原因。`blocked` 对应退出码 2。`ready` 只说明这份配置通过当前环境预检。运行时仍会重新检查，求解失败直接报错。`verify` 检查存储完整性，`reproduce` 另行计算并逐输出比较。引用外部资产或算法时在相应命令上指定 `--workspace work`。

## 从 Python 到同一个桌面工程

将 `work` 替换为桌面项目目录下的 `outputs/studio/experiments`，即可在桌面打开以下工程。若使用独立配置，目录为 `outputs/studio/profiles/<profile>/experiments`。CLI 的 `run --out` 写入独立运行目录。需要共用可编辑工程时使用 `Workspace` 或 `experiment request --workspace work`，后者从标准输入读取一个 JSON 动作。

```python
from deeptelecom.experiments import Workspace, example

ws = Workspace("work")
p = example()
p.id = "link_lab"
p.name = "Pilot-free QPSK link"
e = p.experiment()
e.node("noise").params["snr_db"] = 4.0
revision = ws.save(p, 0)
args = dict(projectId=p.id, experimentId=e.id, revision=revision)
check = ws.dispatch(dict(action="preflight", **args))
if check["status"] != "ready":
    raise ValueError(check["reason"])
r = ws.dispatch(dict(action="run", **args))
print(
    ws.dispatch(dict(action="query", projectId=p.id, runId=r["runId"], node="ber", port="metrics"))
)
```

新项目以修订 0 保存。修改现有工程先调用 `p, revision = ws.load("link_lab")`。保存若提示版本过期，重新读取并合并改动。`get` 返回当前定义、历史运行和活动任务。`diff` 比较修订。`experiment migrate old.json --out new.json` 可把兼容的旧场景包装成场景资产和 `scene.channel` 实验。外部地图仍需原资产和相应权限。

## 让外部 MCP 客户端操作

以 Windows EXE 和参数 `--mcp` 启动 stdio。`studio_experiment` 的 `action` 选择操作，`arguments` 传相应字典。下表列出常用顺序。

| 目的 | 操作与关键字段 |
| --- | --- |
| 发现 | `examples` 可带 `id`，`catalog` 可带 `kind` 或 `projectId`，`schema` 的 `type` 可以是 `project`、`scene`、`tensor`、`program` 或 `language` |
| 编辑 | `save` 带 `project, revision`，`edit` 带 `projectId, experimentId, revision, edits`。端口写作 `node.port` |
| 预检 | `validate` 或 `preflight` 支持已保存的 `projectId` 或内联 `project`，可传 `targets`。`verify_preflight` 带 `checkId, sha256` |
| 运行 | `run` 或 `submit` 带工程、实验、修订，可设 `force`。`pause`、`resume`、`cancel`、`status` 带 `projectId, runId`，后台任务需要常驻 Studio 服务 |
| 取数 | `result` 返回引用，`query` 加 `node, port, offset, limit`，一次最多 256 项。`spectrum` 接受 `output` 和 16 到 4096 个样点的窗口 |
| 复核 | `verify`、`report`、`replay`、`export` 使用 `projectId, runId`。建议另存已核对的 SHA-256，避免把存储校验误作独立验证 |

例如下面的操作把现有工程的噪声参数改成 8 dB。使用最近一次 `get` 返回的修订。遇到超时先核对最新状态，避免重复写入。

```json
{"action":"edit","arguments":{"projectId":"link_lab","experimentId":"main","revision":1,"edits":[{"op":"configure","id":"noise","params":{"snr_db":8}}]}}
```

## 评价时变 OFDM 信道

在未同步、FFT 从零起帧且前缀覆盖所有路径的实验中，可给已有接收机增加独立的评价分支。将同一上游节点的 CIR 输出分别接到 `channel.apply` 与 `channel.cfr_track` 的 `cir` 输入。将 `ofdm.demodulate` 的接收网格同时送入参考节点和 `ofdm.track`。只有跟踪器需要已知导频。将两个节点的 `cfr` 分别接到 `metrics.cfr_track` 的 `reference` 和 `estimate`。

评价节点返回 NMSE、每行有效载波数和评分符号数。默认只评数据行。参考仅使用接收网格的布局信息。真值不能送入跟踪器或均衡器。使用者应核对两条分支的传播源一致。额外串接的频偏或信道不会自动进入参考。同步后的静态信道请连接 `metrics.cfr_sync` 和同步器的 `metrics` 输出。详见[参考定义和适用条件](physics.md#时变信道的逐符号参考)。

## 项目算法与数据

本机审阅者可查看 `examples/iq_limiter.py`，用下列命令检查受限标量函数。先查看目标修订和待注册源代码，核对接口及摘要。最后一条命令中的 `<SHA256>` 需要替换成审阅过的值。

```powershell
$current = '{"action":"get","projectId":"link_lab"}' | python -m deeptelecom experiment request --workspace work | ConvertFrom-Json
$current.revision
python -m deeptelecom experiment inspect-algorithm examples/iq_limiter.py
python -m deeptelecom experiment register examples/iq_limiter.py --project-id link_lab --workspace work --revision $current.revision --authorize-sha256 <SHA256>
```

注册后可在组件库找到 `project.soft_limit`。在前缀和噪声节点之间插入它，将 `prefix.waveform` 连到新节点的 `waveform` 输入，再把它的同名输出连到 `noise.waveform`。外部客户端可以 `propose_algorithm`。授权只在本机可信审阅界面或 CLI 完成，变更后要重新核对摘要。

更一般的算法使用 `--interface tensor --contract contract.json`。`experiment schema --type program` 输出合同，`--type language` 输出实际允许的数值函数、字段、关键字和资源边界。举例把下面的函数保存为 `rotate.py`。函数名决定组件名，输入参数须与端口同名，有默认值的参数对应可调标量。

```python
def rotate(x, angle=0.0):
    return {"y": x * np.exp(1j * angle)}
```

```json
{
  "inputs": {"x": {"kind":"Symbols","unit":"1","axes":["symbol"],"shape":[512],"dtype":"complex128"}},
  "outputs": {"y": {"kind":"Symbols","unit":"1","axes":["symbol"],"shape":[512],"dtype":"complex128"}},
  "parameters": {"angle": {"unit":"rad","minimum":-3.141593,"maximum":3.141593}}
}
```

输入的坐标系、采样率、载频、时间基准和归一化需与上游声明匹配。查看验证结果后按实际物理约定填写。张量函数由独立进程中的受限语法解释器处理，`np` 由解释器提供。禁止导入、任意文件和网络访问、启动进程与安装依赖。每端口最多 1,048,576 项，输入及输出各限 8 MiB，源文件与合同各限 24 KiB，单次进程超时 10 秒。这个接口不运行任意 Python 包。

授权的本地数值数据用 `import-tensor` 或 `attach_tensor` 引入。使用明确的类型、轴名、形状、单位和来源。训练与测试使用独立样本，测试标签只交给评估器。智能体数据查询只允许观测、预测和声明的先验。真实值、未来状态和标签不能通过此接口读取。角色检查无法证明数据来源无误，仍需独立检查行程、地点和时间重叠。

## 实验组、反馈与迁移

```python
from deeptelecom.experiments import Study, Workspace

ws = Workspace("work")
p, revision = ws.load("link_lab")
p.groups.append(
    Study(
        id="snr",
        name="SNR sweep",
        experimentId="main",
        variables={"noise.snr_db": [2.0, 6.0, 10.0]},
        repeats=4,
        budget=12,
        metric="ber.metrics",
        index=0,
    )
)
revision = ws.save(p, revision)
args = dict(projectId=p.id, revision=revision, groupId="snr")
print(ws.dispatch(dict(action="estimate_group", **args)))
part = ws.dispatch(dict(action="group", batchSize=3, **args))
result = ws.dispatch(
    dict(action="resume_group", projectId=p.id, revision=revision, groupRunId=part["groupRunId"])
)
print(ws.dispatch(dict(action="verify_group", projectId=p.id, groupRunId=result["groupRunId"])))
```

目标函数选择一个有物理意义的量。保持相同外生样本时，不要改变随机源的节点 ID 和种子。检查点绑定工程、算法、环境与已完成运行的校验和。暂停后可继续，通过验证的试验不会重复执行。遇到损坏或环境不一致时保留原记录并另开实验组。

运行 `python examples/beam_replay.py --out motion` 可查看延迟反馈示例和六次仿真。状态按时隙交付给传播或环境节点，控制器只接收已送达的观测。反馈边必须指定正延迟。实际硬件、时钟漂移和场地校准需要独立证据。

工程转移使用 `pack --workspace work --project-id link_lab --revision 2 --out lab.zip`，修订号以当前值为准。打包数据需确认许可并显式添加 `--include-data`。接收端先执行 `inspect-package lab.zip`，审阅后执行 `unpack lab.zip --workspace other --authorize-sha256 <SHA256>`。以上子命令均以 `python -m deeptelecom experiment` 开头。接收目录不能已有同 ID 工程。包中保留定义、引用的算法和选定资产，运行记录需另外导出。

## 结果可以说明什么

归档包括配置、算法实现、种子、依赖、设备、假设、访问记录和输出校验和。解析公式核对、仿真重放与实测验证分开报告。模拟工程默认 `physicalValidation=unvalidated`。对公式或其他仿真器的复算一致性不能授予真实场地的测量验证等级。
