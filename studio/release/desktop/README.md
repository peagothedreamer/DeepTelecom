# DeepTelecom Studio · Windows

双击 EXE 打开工作台。点击左上角项目名新建场景，按 Shift+A 添加对象，Ctrl+Enter 运行，F3 搜索命令，Ctrl+S 保存配置。界面需要 [WebView2](https://developer.microsoft.com/microsoft-edge/webview2/)。默认 CPU 解析实验无需安装额外软件。Sionna RT 和 MATLAB LTE 需单独准备。

## MCP 与工程

在「实验」工作区选择示例或新建实验。修改节点后先验证，运行后到「分析」查看张量、曲线和对照。外部客户端可用 `studio_experiment` 编辑和运行同一工程。发生修订冲突时，先重新读取工程再应用新修改。实验组支持从通过校验的检查点继续。

实验工程见 `outputs/studio/experiments`。迁移与重放见安装目录中的 `docs/experiments.md`，物理适用范围见 `docs/physics.md`。外部智能体可提交受限算法提案，用户在本地核对代码、合同和摘要后方可授权。

点击底栏 **MCP** 配置客户端或复制设置。其他本机 stdio 客户端可直接以 EXE 绝对路径为 command、`["--mcp"]` 为 args。初次使用可先双击 EXE 完成展开。直接以 MCP 启动时，建议为首次展开预留 180 秒，单次计算预留 600 秒。只连接可信客户端，它们能编辑和求解。关闭窗口后客户端仍可工作，最后一个连接退出后服务停止。

- 打开 **MCP → 项目目录**。实验和草稿位于 `outputs/studio/`，导出文件在 exports，启动日志在 `outputs/service.log`。
- 地图 ZIP 放入 `outputs/studio/inbox/`。通过 studio_import_map 注册文件名，再用 map_load 加载。地图需自行备份。
- 不同版本各自展开到 `%LOCALAPPDATA%\DeepTelecom\Studio`。升级前保存配置和归档。重开所需地图后导入配置，再为当前版本重新配置客户端。

## 修改已安装的源码

先备份并关闭所有窗口与客户端。修改 Python 后端后重启即可。修改界面或共享命令后，安装带 npm 的 Node.js 22.12+ 并运行 Rebuild-UI.cmd。恢复旧版时同时还原 `studio/dist/` 和 `studio/core.cjs`。

结果仅供仿真对照。许可见安装目录下的 LICENSE 与 THIRD_PARTY.md。
