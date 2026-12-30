# 开发与打包

## 改哪里

| 任务 | 入口 |
| --- | --- |
| 计算模型、信道与配置 | [deeptelecom/](deeptelecom/)、[config.py](deeptelecom/config.py)、[configs/](configs/) |
| 实验工程、合同、编译、执行、缓存 | [project.py](deeptelecom/experiments/project.py)、[contracts.py](deeptelecom/experiments/contracts.py)、[graph.py](deeptelecom/experiments/graph.py)、[engine.py](deeptelecom/experiments/engine.py) |
| 组件定义、项目级算法与研究设计 | [registry.py](deeptelecom/experiments/registry.py)、[algorithms.py](deeptelecom/experiments/algorithms.py)、[studies.py](deeptelecom/experiments/studies.py) |
| 实验编辑器与共用 API | [experiments/](studio/src/experiments/)、[workspace.py](deeptelecom/experiments/workspace.py)、[service.py](deeptelecom/experiments/service.py) |
| 兼容的场景科研模块 | [modules.json](studio/backend/modules.json)、[workflows/](studio/backend/workflows/) |
| 调度、求解、归档 | [worker.py](studio/backend/worker.py)、[solver.py](studio/backend/solver.py)、[receipts.py](studio/backend/receipts.py) |
| 视口、表单与分析 | [App.tsx](studio/src/App.tsx)、[viewport/](studio/src/viewport/)、[Research.tsx](studio/src/Research.tsx)、[analysis/](studio/src/analysis/) |
| 编辑命令和外部操作 | [operators/](studio/src/operators/)、[control/](studio/src/control/)、[studio_mcp.py](deeptelecom/studio_mcp.py) |
| 无窗口运行与状态同步 | [core.mjs](studio/core.mjs)、[shared_core.py](studio/backend/shared_core.py)、[projectSync.ts](studio/src/projectSync.ts) |
| Windows 窗口与 stdio | [Studio.cs](studio/release/desktop/Studio.cs)、[studio_desktop.py](studio_desktop.py)、[studio_stdio.py](studio_stdio.py)、[studio_setup.py](studio_setup.py) |

## 新增实验

先在[实验工作区](docs/experiments.md)组合现有节点。工程独有的算法可以作为受限函数注册。新增内置节点时，在对应计算包定义 `Definition`，由 `builtin_registry` 汇集。共用 `Params`、`Port`、`Spec` 约束输入和输出，显式声明依赖、适用范围、计算量、访问角色和缓存条件。测试应覆盖独立数值对照、非法连接及归档复算。

运行 `python -m tools.experiment_catalog` 刷新机器可读目录。只有可在静态页面运行、无外部依赖的节点才考虑加入网页白名单。修改 SDK 配置时同步执行 `python -m tools.schemas`，重建并验证网页。

## 维护既有场景模块

完成 [环境安装](README.md#从源码运行) 后，在新分支试跑链路余量示例。生成器只修改注册表并新增一个 Python 模块，重名时拒绝覆盖。

```powershell
python -m scripts.new_workflow link_margin --label "Link margin" --zh "链路余量"
python -m pytest -q tests/test_workflow_contract.py
npm --prefix studio run build:core
npm --prefix studio run build
python -m examples.mcp_study --margin
```

最后一条使用 Windows stdio。重启后在「实验」工作区的场景与 SDK 模块入口检查。表单和 MCP 共用字段。

- 独立示例用 FIELDS 和 run。默认参考 SINR 为 14 dB，目标为 10 dB，余量应为 4 dB。
- 当前场景用 SCENE_FIELDS 和 run_scene。按帧读取 arrays["sinr_db"]，减去目标值。通过 job.check 核验，返回 metrics、series 和 notes。参考 [示例实现](examples/link_margin.py) 和 [回归测试](tests/test_new_workflow.py)。
- 外部客户端用 studio_read 查询 research_list_modules，再用 studio_apply 执行 `{"operator":"research_run","arguments":{"module":"link_margin","linked":true,"params":{"target":10}}}`。保留返回的 runId。多项编辑用 history_apply_transaction 一次提交，导出走预览和确认。

## 回归检查

Git 工作树使用下方的 `--include-new` 检查源码。使用源码 ZIP 时，先在全新解压目录运行 `python -B -m scripts.check_repository`。构建后的 `studio/dist`、`studio/core.cjs` 和 `outputs` 都是本地产物，无 Git 索引时检查器会拒绝这些文件。此时其余检查可在开发副本执行。

```sh
python -m ruff check .
python -m ruff format --check .
python -m scripts.check_repository --include-new
python -m tools.experiment_catalog --check
python -m pytest -q -m "not rt and not gpu"
npm --prefix studio run format:check
python -m studio.verify_core
```

修改 SDK 配置后执行 `python -m tools.schemas` 并核对差异。修改共享界面代码后重建前端和核心。Windows 端到端测试使用隔离项目，界面测试需本机 Chrome。每次选取新输出路径。

```powershell
python -m studio.verify_core --desktop --out outputs/stdio.json
python -m studio.verify_experiments --out outputs/experiments-check
python -m studio.verify_project_sync --out outputs/sync.json
python -m studio.verify_layout --out outputs/layout
python -m studio.verify_shared --local --qpsk --out outputs/shared
```

## 构建 Windows x64 EXE

使用经校验的干净源码副本。按 [Windows 运行库清单](registry/rights_manifest.yaml) 使用 python-build-standalone 20261013 的 CPython 3.12.15 x64 独立环境、官方 Node.js x64 22.12+（node.exe 旁需有 LICENSE）、npm 和 .NET Framework 4.8。构建器从当前源码编译并校验 WebView2 SDK。已缓存时可加 `--webview2-sdk` 指定对应的 .nupkg。

```powershell
python -B -m scripts.check_repository
python -m pip install -r requirements.txt -r requirements-mcp.txt Pillow
python -m studio.release.build_desktop --out dist/desktop
python -m scripts.verify_claims --desktop-exe dist/desktop/DeepTelecom-Studio.exe --out outputs/desktop-claims.json
python -m studio.release.verify_desktop --exe dist/desktop/DeepTelecom-Studio.exe --out outputs/desktop-check
```

手工 Windows 工作流使用 `uv==0.13.1` 选择受管理的解释器。构建器核对清单固定的本机二进制、第三方声明和源码，差异会阻止输出。手工工作流仅做验证，不上传 EXE。交付前核对 EXE 与同名 .sha256、独立源码包、依赖许可和实际安装环境。`python -m scripts.verify_claims --out outputs/claims.json` 检查本地声明一致性，附加 `--require-release` 检查发布条件。不要提交虚拟环境、运行记录、地图、实测数据或凭据。可选 RT 依赖见 [requirements-rt.txt](requirements-rt.txt)。切换设备前执行 `python -m deeptelecom capabilities`。
