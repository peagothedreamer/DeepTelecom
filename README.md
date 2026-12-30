# DeepTelecom Studio

在同一个工程里布置无线场景、编排信号处理和感知算法，比较每次运行的曲线、张量与统计结果。也可以从一段 IQ 或一个数据集开始。支持 Python、命令行和外部 MCP 客户端无窗口运行。

## 产品演示

**v0.5.1 · 2 分 14 秒**　[中文原片 · 1080p60](https://github.com/peagothedreamer/DeepTelecom/releases/download/v0.5.1/DeepTelecom-Studio-v0.5.1-ZH-1080p60.mp4) · [English · 1080p60](https://github.com/peagothedreamer/DeepTelecom/releases/download/v0.5.1/DeepTelecom-Studio-v0.5.1-EN-1080p60.mp4) · [双语离线包（含播放器）](https://github.com/peagothedreamer/DeepTelecom/releases/download/v0.5.1/DeepTelecom-Studio-v0.5.1-ZH-EN-1080p60.zip)

https://github.com/user-attachments/assets/e51235e8-a46b-44e0-90a6-fbce5e2cdfc1

<details>
<summary>Watch in English · 2:14</summary>

https://github.com/user-attachments/assets/5a43b734-3064-4cac-b528-9865a85de151

</details>

`00:17` 紫金港校区建模 · `00:59` 无人机信道回放 · `01:14` MCP 智能体选址 · `01:41` OFDM 节点编辑器 · `01:48` 波束赋形

## 工作台

![3.5 GHz 合成街区的传播路径、覆盖和轨迹 SINR](docs/studio.png)

热力图给出直达功率估计，底部显示移动终端沿轨迹的 SINR。仿真结果未经实测验证。

![从比特源到 BER 和 EVM 的可编辑实验图](docs/experiment.png)

[实验入门](docs/experiments.md) · [物理公式与适用范围](docs/physics.md) · [示例工程](examples/) · [构建与检查](DEVELOPMENT.md)

## Windows 快速开始

1. 使用本地 Windows 构建时，双击 `DeepTelecom-Studio.exe`。首次使用会展开运行库。桌面窗口使用 [WebView2](https://developer.microsoft.com/microsoft-edge/webview2/)，无需另装 Python 或 Node.js。
2. 点击左上角项目名新建场景或打开预设。按 **Shift+A** 添加对象，在右侧调整属性。按 **F3** 搜索操作。
3. 在「场景」按 **Ctrl+Enter** 运行，沿时间轴查看路径和信号变化。按 **Ctrl+S** 保存配置，外部地图需另行保留。
4. 进入「实验 → 节点编辑器」，从「示例」打开 OFDM 工程，选择噪声节点，修改信噪比。验证后运行，在「分析」检查 BER 和 EVM。用运行菜单强制重算可绕过缓存。

默认使用 CPU。Sionna RT、GPU 和 MATLAB LTE 有独立的依赖与预检条件。具体节点可用性以当前运行环境为准。网页 Generate 只开放浏览器本地 CPU 支持的工程子集。

## 接入 MCP

点击底栏 **MCP** 配置 Codex、Claude Code 或 Cursor。其他支持本机 stdio 的客户端可以直接启动 EXE。将以下示例中的路径换成实际位置，保留已有设置。

```json
{
  "mcpServers": {
    "deeptelecom": {
      "command": "C:/Apps/DeepTelecom-Studio.exe",
      "args": ["--mcp"]
    }
  }
}
```

重新加载 MCP 后，先让客户端「列出当前工程中的基站和终端，不修改场景」。确认工程后，可以要求它运行以下实验。

> 新建空白工程，在基站与移动终端间放一栋建筑。用 3.5 GHz、101 帧 CPU 解析仿真找出 SINR 最低的帧，给出运行编号并核对归档。

| 任务 | MCP 工具 |
| --- | --- |
| 选择项目、读取状态 | studio_channels、studio_context |
| 创建和编辑实验图、验证、实验组、运行与查询 | studio_experiment |
| 发现操作、参数和实验流程 | studio_operators、studio_skills |
| 查询结果、编辑和计算 | studio_read、studio_apply |
| 注册地图 ZIP | studio_import_map，仅接受当前工程 inbox 中的文件名 |
| 预览、确认与导出 | studio_plan、studio_execute |

只连接可信客户端，它们可以修改工程和使用本机算力。关闭窗口后，已连接的客户端可继续运行。升级、权限与数据目录见 [桌面说明](studio/release/desktop/README.md)。

## 从源码运行

使用 Python 3.12 虚拟环境和 Node.js 22.12 或更高的兼容版本，在仓库根目录执行以下命令。如果使用源码 ZIP，先在刚解压的目录执行 `python -B -m scripts.check_repository` 检查文件范围，再安装和构建。

```sh
python -m pip install -e ".[dataset,dev]"
npm --prefix studio ci
npm --prefix studio run build:core
npm --prefix studio run build
python -m studio.verify_core
```

仅使用 SDK 时，完成第一条安装命令即可运行 `python -m deeptelecom experiment run examples/ofdm.json --out outputs/ofdm`。Windows 上运行 `python -m examples.mcp_study` 可在隔离工程中完成 8 帧实验。前端开发预览使用 `python -m studio.launch`。

## 范围与许可

Studio 软件、实验工程格式、张量合同和各子数据集独立版本管理。DTUAV-V1 Partial Release 的清单含 44,988 条记录。论文中的 50,000 是完整研究数据范围。软件不附带这些数据、外部地图、私有材料表或 MATLAB。范围与来源见 [声明清单](registry/claims.json)。

[新增实验与构建 EXE](DEVELOPMENT.md) · [MIT](LICENSE) · [第三方许可](THIRD_PARTY.md)
