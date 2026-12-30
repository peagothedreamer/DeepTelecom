using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("DeepTelecom Studio")]
[assembly: AssemblyProduct("DeepTelecom Studio")]
[assembly: AssemblyVersion("__VERSION__.0")]

internal static class Program
{
    internal const string Version = "__VERSION__";
    internal const string Digest = "__DIGEST__";
    internal const string Title = "DeepTelecom Studio";
    internal static string Root;
    internal static bool Check;
    internal static string Output(string name) { return Path.Combine(Root, "outputs", name); }
    internal static string WebViewBin { get { return Path.Combine(Root, @"runtime\webview2"); } }

    [DllImport("user32.dll")]
    static extern bool SetProcessDPIAware();

    [STAThread]
    static int Main(string[] args)
    {
        bool mcp = args.Length > 0 && args[0] == "--mcp";
        int offset = mcp ? 1 : 0;
        Check = args.Length == offset + 2 && args[offset] == "--check";
        if (args.Length != offset && !Check) return 2;
        Root = Check ? Path.GetFullPath(args[offset + 1]) : Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "DeepTelecom", "Studio", Version + "-" + Digest.Substring(0, 8));
        if (Check && (Root.IndexOf(@"\outputs\", StringComparison.OrdinalIgnoreCase) < 0 ||
            String.IsNullOrEmpty(Environment.GetEnvironmentVariable("DT_STUDIO_TEST_SESSION")))) return 2;
        try
        {
            // stdio never initializes a form, WebView2, or a GPU context.
            if (mcp) { Install(null); return Proxy(); }
            SetProcessDPIAware();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            AppDomain.CurrentDomain.AssemblyResolve += delegate(object sender, ResolveEventArgs eventArgs) {
                string name = new AssemblyName(eventArgs.Name).Name;
                if (name != "Microsoft.Web.WebView2.Core" && name != "Microsoft.Web.WebView2.WinForms") return null;
                return Assembly.LoadFrom(Path.Combine(WebViewBin, name + ".dll"));
            };
            string id = @"Local\DeepTelecom.Studio.Window." + Digest.Substring(0, 16);
            if (Check) id += "." + Process.GetCurrentProcess().Id;
            bool first;
            using (var wake = new EventWaitHandle(false, EventResetMode.AutoReset, id, out first))
            {
                if (!first) { wake.Set(); return 0; }
                using (var studio = new Studio(wake)) {
                    Application.Run(studio);
                    return studio.Result;
                }
            }
        }
        catch (Exception e)
        {
            if (Check || mcp) Console.Error.WriteLine(e.Message);
            else MessageBox.Show(e.Message, Title, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    internal static ProcessStartInfo Python(string arguments)
    {
        var info = new ProcessStartInfo(Path.Combine(Root, @"runtime\python.exe"), "-B -s -X utf8 " + arguments);
        info.WorkingDirectory = Root;
        info.UseShellExecute = false;
        info.CreateNoWindow = true;
        info.RedirectStandardInput = info.RedirectStandardOutput = info.RedirectStandardError = true;
        var keys = new System.Collections.Generic.List<string>();
        foreach (string key in info.EnvironmentVariables.Keys) keys.Add(key);
        foreach (string key in keys)
        {
            string upper = key.ToUpperInvariant();
            if (upper.StartsWith("PYTHON") || upper.StartsWith("DT_STUDIO_") || upper.StartsWith("NODE_") ||
                upper.EndsWith("_API_KEY") || upper.EndsWith("_TOKEN") || upper.EndsWith("_SECRET"))
                info.EnvironmentVariables.Remove(key);
        }
        if (Check) info.EnvironmentVariables["DT_STUDIO_TEST_SESSION"] =
            Environment.GetEnvironmentVariable("DT_STUDIO_TEST_SESSION");
        return info;
    }

    static void Forward(Stream input, Stream output)
    {
        byte[] buffer = new byte[16384];
        int n;
        while ((n = input.Read(buffer, 0, buffer.Length)) > 0) {
            output.Write(buffer, 0, n);
            output.Flush();
        }
    }

    static int Proxy()
    {
        using (var child = Process.Start(Python("studio_stdio.py")))
        {
            // Byte streams preserve UTF-8 and line boundaries. Never log to protocol stdout.
            var send = new Thread(delegate() {
                try { Forward(Console.OpenStandardInput(), child.StandardInput.BaseStream); }
                catch (IOException) {}
                catch (InvalidOperationException) {}
                finally { try { child.StandardInput.Close(); } catch (Exception) {} }
            });
            send.IsBackground = true;
            send.Start();
            var errors = child.StandardError.BaseStream.CopyToAsync(Console.OpenStandardError());
            Forward(child.StandardOutput.BaseStream, Console.OpenStandardOutput());
            child.WaitForExit();
            errors.GetAwaiter().GetResult();
            return child.ExitCode;
        }
    }

    internal static void Install(IProgress<int> progress)
    {
        // A desktop launch can race the first MCP call on a fresh machine.
        string key = @"Local\DeepTelecom.Studio.Install." + Digest.Substring(0, 16);
        using (var gate = new Mutex(false, key))
        {
            try { if (!gate.WaitOne(TimeSpan.FromMinutes(4))) throw new TimeoutException("Studio install timeout"); }
            catch (AbandonedMutexException) {}
            try { Extract(progress); }
            finally { gate.ReleaseMutex(); }
        }
    }

    static void Extract(IProgress<int> progress)
    {
        const string marker = ".studio-install";
        if (Directory.Exists(Root))
        {
            var file = Path.Combine(Root, marker);
            if (!File.Exists(file) || File.ReadAllText(file).Trim() != Digest)
                throw new IOException("目录中已有其他项目。原始文件未改动。请先备份。\n" + Root);
            return;
        }
        string stage = Root + ".partial-" + Guid.NewGuid().ToString("N").Substring(0, 8);
        using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("Project.zip"))
        using (var hash = SHA256.Create())
        {
            string actual = BitConverter.ToString(hash.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
            if (actual != Digest) throw new InvalidDataException("文件校验失败，请重新获取完整程序。");
            stream.Position = 0;
            Directory.CreateDirectory(stage);
            using (var archive = new ZipArchive(stream, ZipArchiveMode.Read))
            {
                int index = 0;
                foreach (var item in archive.Entries)
                {
                    string rel = item.FullName;
                    string file = Path.GetFullPath(Path.Combine(stage, rel));
                    if (rel.Contains(":") || rel.Contains("\\") || rel.Contains("../") ||
                        !file.StartsWith(stage + "\\", StringComparison.OrdinalIgnoreCase))
                        throw new InvalidDataException("Invalid project path");
                    Directory.CreateDirectory(Path.GetDirectoryName(file));
                    using (var input = item.Open())
                    using (var output = new FileStream(file, FileMode.CreateNew, FileAccess.Write))
                    {
                        input.CopyTo(output);
                        if (output.Length != item.Length) throw new InvalidDataException(rel);
                    }
                    if (progress != null && ++index % 48 == 0) progress.Report(5 + 70 * index / archive.Entries.Count);
                }
            }
        }
        File.WriteAllText(Path.Combine(stage, marker), Digest);
        Directory.Move(stage, Root);
    }
}

internal sealed class Studio : Form
{
    readonly EventWaitHandle wake;
    readonly Label status = new Label();
    readonly Label hint = new Label();
    readonly ProgressBar progress = new ProgressBar();
    readonly Button folder = new Button();
    readonly Button dismiss = new Button();
    readonly System.Windows.Forms.Timer tick = new System.Windows.Forms.Timer();
    readonly StringBuilder log = new StringBuilder();
    Process owner;
    bool ready, failed, closing, probing, flushing, allowClose;
    internal int Result = 1;

    protected override bool ShowWithoutActivation { get { return Program.Check; } }

    internal Studio(EventWaitHandle signal)
    {
        wake = signal;
        Text = Program.Title;
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        AutoScaleDimensions = new SizeF(96F, 96F);
        AutoScaleMode = AutoScaleMode.Dpi;
        StartPosition = Program.Check ? FormStartPosition.Manual : FormStartPosition.CenterScreen;
        if (Program.Check) { ShowInTaskbar = false; Location = new Point(-30000, -30000); }
        Font = new Font("Microsoft YaHei UI", 10F);
        ClientSize = new Size(535, 246);
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        BackColor = Color.FromArgb(23, 28, 36);
        ForeColor = Color.FromArgb(234, 240, 250);
        var name = new Label { Text = Program.Title, Font = new Font("Segoe UI", 18F, FontStyle.Bold) };
        name.SetBounds(26, 16, 380, 48);
        var version = new Label { Text = "v" + Program.Version, ForeColor = Color.LightSteelBlue, TextAlign = ContentAlignment.MiddleRight };
        version.SetBounds(410, 20, 90, 40);
        status.SetBounds(30, 78, 470, 28);
        status.Text = "正在准备实验环境";
        hint.SetBounds(30, 111, 470, 63);
        hint.ForeColor = Color.LightSteelBlue;
        hint.Text = "首次运行会展开工作台和本机运行库。";
        hint.AutoEllipsis = true;
        progress.SetBounds(30, 189, 470, 6);
        progress.Style = ProgressBarStyle.Continuous;
        SetupButton(folder, "项目目录", 229);
        SetupButton(dismiss, "关闭", 370);
        Controls.AddRange(new Control[] { name, version, status, hint, progress, folder, dismiss });
        folder.Click += delegate { OpenProject(); };
        dismiss.Click += delegate { Close(); };
        tick.Interval = 350;
        tick.Tick += async delegate {
            if (wake.WaitOne(0)) {
                if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
                Show(); Activate();
            }
            if (closing || flushing || !ready) return;
            if (Program.Check && File.Exists(Program.Output("desktop-close"))) Close();
            else if (owner.HasExited) Failure("本机连接已停止。请查看 outputs/service.log。");
            else if (Program.Check && !probing && File.Exists(Program.Output("desktop-probe"))) {
                probing = true;
                try {
                    foreach (Control child in Controls)
                        if (child is Workbench) await ((Workbench)child).Probe();
                } catch (Exception e) { Failure(e.Message); }
            }
        };
        Shown += async delegate { tick.Start(); await Boot(); };
        FormClosing += ClosingStudio;
    }

    static void SetupButton(Button button, string text, int x)
    {
        button.SetBounds(x, 181, 130, 38);
        button.Text = text;
        button.BackColor = Color.FromArgb(43, 52, 67);
        button.FlatStyle = FlatStyle.Flat;
        button.FlatAppearance.BorderSize = 0;
        button.Visible = false;
    }

    void OpenProject()
    {
        if (Program.Check) return;
        try { Process.Start(new ProcessStartInfo(Program.Root) { UseShellExecute = true }); }
        catch (Exception e) { MessageBox.Show(this, e.Message, Program.Title); }
    }

    async Task Boot()
    {
        try
        {
            if (Directory.Exists(Program.Root)) hint.Text = "正在打开本机项目，保留已有修改与实验记录。";
            var reporter = new Progress<int>(v => { if (!closing && progress.Value < v) progress.Value = v; });
            await Task.Run(() => Program.Install(reporter));
            if (closing) return;
            progress.Value = 78;
            status.Text = "正在连接实验引擎";
            hint.Text = "手动编辑与外部 MCP 客户端共享同一个项目。";
            owner = new Process { StartInfo = Program.Python("studio_desktop.py attach --window") };
            owner.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e) {
                if (e.Data != null) lock (log) { if (log.Length < 32768) log.AppendLine(e.Data); }
            };
            owner.Start();
            owner.BeginErrorReadLine();
            var read = owner.StandardOutput.ReadLineAsync();
            if (await Task.WhenAny(read, Task.Delay(180000)) != read)
                throw new TimeoutException("连接超时，请查看 outputs/service.log。");
            if (closing) return;
            int port;
            if (!Int32.TryParse(await read, out port) || port < 1 || port > 65535)
                throw new IOException("实验引擎启动失败。请查看 outputs/service.log 和 outputs/launcher.log。");
            var capability = owner.StandardOutput.ReadLineAsync();
            if (await Task.WhenAny(capability, Task.Delay(10000)) != capability ||
                String.IsNullOrEmpty(await capability) || capability.Result.Length != 64)
                throw new IOException("本地工作台授权通道未就绪。");
            progress.Value = 92;
            status.Text = "正在载入工作台";
            hint.Text = "启动独立桌面窗口。";
            await ShowWorkspace("http://127.0.0.1:" + port + "/", capability.Result);
            if (closing) return;
            ready = true;
            Result = 0;
        }
        catch (Exception e)
        {
            if (!closing) {
                lock (log) log.AppendLine(e.ToString());
                Failure(e.Message);
            }
        }
    }

    async Task ShowWorkspace(string address, string reviewKey)
    {
        var view = new Workbench(this, address, OpenProject, Failure);
        Controls.Add(view);
        view.SendToBack();
        await view.Initialize(reviewKey);
        if (closing) return;
        foreach (Control control in Controls) if (control != view) control.Visible = false;
        FormBorderStyle = FormBorderStyle.Sizable;
        MaximizeBox = true;
        MinimumSize = new Size(800, 560);
        if (Program.Check) ClientSize = new Size(1440, 900);
        else {
            var area = Screen.FromControl(this).WorkingArea;
            Size = new Size(Math.Min(1600, area.Width), Math.Min(1000, area.Height));
            Location = new Point(area.Left + (area.Width - Width) / 2, area.Top + (area.Height - Height) / 2);
            if (area.Width <= 1600) WindowState = FormWindowState.Maximized;
        }
        view.BringToFront();
        if (!Program.Check) view.Focus();
        if (Program.Check) await view.Check();
    }

    void Failure(string reason)
    {
        if (closing || failed) return;
        failed = true;
        Result = 1;
        ready = false;
        if (Program.Check) Console.Error.WriteLine(reason);
        foreach (Control item in Controls) item.Visible = !(item is Workbench);
        progress.Visible = false;
        status.Text = "工作台启动未完成";
        hint.Text = reason;
        folder.Visible = Directory.Exists(Program.Root);
        dismiss.Visible = true;
        if (File.Exists(Path.Combine(Program.Root, ".studio-install"))) {
            try {
                Directory.CreateDirectory(Program.Output(""));
                lock (log) File.WriteAllText(Program.Output("launcher.log"), reason + "\n" + log.ToString());
            } catch (IOException) {}
        }
        if (Program.Check) Close();
    }

    async void ClosingStudio(object sender, FormClosingEventArgs e)
    {
        if (closing) return;
        if (!failed && !ready && e.CloseReason == CloseReason.UserClosing && owner == null) {
            e.Cancel = true;
            return;
        }
        if (ready && !failed && !allowClose && e.CloseReason == CloseReason.UserClosing) {
            e.Cancel = true;
            if (flushing) return;
            flushing = true;
            bool synced = false;
            foreach (Control control in Controls) {
                if (!(control is Workbench)) continue;
                control.Enabled = false;
                try { synced = await ((Workbench)control).Flush(); }
                catch (Exception ex) { lock (log) log.AppendLine(ex.ToString()); }
                if (!control.IsDisposed) control.Enabled = true;
            }
            flushing = false;
            if (closing || failed) return;
            if (!synced) {
                if (Program.Check) { Failure("Project sync failed before closing."); return; }
                if (MessageBox.Show(this, "未能确认最新编辑已保存。仍然关闭窗口？",
                    Program.Title, MessageBoxButtons.YesNo, MessageBoxIcon.Warning,
                    MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
            }
            allowClose = true;
            BeginInvoke(new Action(Close));
            return;
        }
        closing = true;
        tick.Stop();
        if (owner != null) {
            try {
                owner.StandardInput.Close();
                if (Program.Check) owner.WaitForExit(10000);
            } catch (InvalidOperationException) {}
        }
    }
}

internal sealed class Workbench : WebView2
{
    readonly Form parent;
    readonly string address;
    readonly Action openProject;
    readonly Action<string> fail;
    readonly JavaScriptSerializer json = new JavaScriptSerializer();
    TaskCompletionSource<bool> flushed;
    bool registering;
    public Workbench(Form host, string origin, Action open, Action<string> failure)
    {
        parent = host;
        address = origin;
        openProject = open;
        fail = failure;
        Dock = DockStyle.Fill;
        DefaultBackgroundColor = Color.FromArgb(23, 28, 36);
    }

    public async Task Initialize(string reviewKey)
    {
        CoreWebView2Environment.SetLoaderDllFolderPath(Program.WebViewBin);
        CoreWebView2Environment env;
        try {
            var options = new CoreWebView2EnvironmentOptions();
            if (Program.Check) options.AdditionalBrowserArguments = "--disable-backgrounding-occluded-windows";
            env = await CoreWebView2Environment.CreateAsync(null, Program.Output("WebView2"), options);
        } catch (WebView2RuntimeNotFoundException) {
            throw new InvalidOperationException("请安装 Microsoft Edge WebView2 Evergreen Runtime（x64）后重新打开。命令行 MCP 仍可使用。");
        }
        await EnsureCoreWebView2Async(env);
        var core = CoreWebView2;
        string reviewUrl = address + "api/experiments/algorithms";
        core.AddWebResourceRequestedFilter(reviewUrl, CoreWebView2WebResourceContext.All);
        core.WebResourceRequested += delegate(object sender, CoreWebView2WebResourceRequestedEventArgs e) {
            if (e.Request.Method == "POST" && e.Request.Uri == reviewUrl)
                e.Request.Headers.SetHeader("X-Studio-Review", reviewKey);
        };
        core.Settings.AreDevToolsEnabled = false;
        core.Settings.IsStatusBarEnabled = false;
        core.Settings.AreDefaultContextMenusEnabled = false;
        core.Settings.IsZoomControlEnabled = false;
        core.Settings.AreHostObjectsAllowed = false;
        core.Settings.AreBrowserAcceleratorKeysEnabled = false;
        core.Settings.IsWebMessageEnabled = true;
        core.NavigationStarting += delegate(object sender, CoreWebView2NavigationStartingEventArgs e) {
            if (!e.Uri.StartsWith(address, StringComparison.Ordinal) &&
                !e.Uri.StartsWith("blob:" + address, StringComparison.Ordinal)) e.Cancel = true;
        };
        core.NewWindowRequested += delegate(object sender, CoreWebView2NewWindowRequestedEventArgs e) {
            e.Handled = true;
            Uri url;
            if (Program.Check || !e.IsUserInitiated || !Uri.TryCreate(e.Uri, UriKind.Absolute, out url) ||
                url.Scheme != Uri.UriSchemeHttps) return;
            BeginInvoke(new Action(delegate {
                if (MessageBox.Show(parent, "在系统浏览器打开外部链接？\n" + url.AbsoluteUri,
                    Program.Title, MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes)
                    Process.Start(new ProcessStartInfo(url.AbsoluteUri) { UseShellExecute = true });
            }));
        };
        core.WebMessageReceived += Message;
        core.DownloadStarting += Download;
        core.ProcessFailed += delegate(object sender, CoreWebView2ProcessFailedEventArgs e) {
            if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited ||
                e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited)
                fail("工作台显示进程已退出。请重新打开 Studio。");
        };
        var loaded = new TaskCompletionSource<bool>();
        core.NavigationCompleted += delegate(object sender, CoreWebView2NavigationCompletedEventArgs e) {
            if (e.IsSuccess) loaded.TrySetResult(true);
            else if (e.WebErrorStatus != CoreWebView2WebErrorStatus.OperationCanceled)
                loaded.TrySetException(new IOException("工作台载入失败。请检查本机服务。"));
        };
        core.Navigate(address);
        if (await Task.WhenAny(loaded.Task, Task.Delay(60000)) != loaded.Task)
            throw new TimeoutException("工作台载入超时。");
        await loaded.Task;
    }

    void Download(object sender, CoreWebView2DownloadStartingEventArgs e)
    {
        if (Program.Check) { e.Cancel = true; return; }
        var wait = e.GetDeferral();
        e.Handled = true;
        BeginInvoke(new Action(delegate {
            try {
                using (var dialog = new SaveFileDialog()) {
                    dialog.FileName = Path.GetFileName(e.ResultFilePath);
                    dialog.OverwritePrompt = true;
                    if (dialog.ShowDialog(parent) == DialogResult.OK) e.ResultFilePath = dialog.FileName;
                    else e.Cancel = true;
                }
            } catch (Exception) { e.Cancel = true; }
            finally { wait.Complete(); }
        }));
    }

    void Message(object sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        if (e.Source != address || CoreWebView2.Source != address) return;
        string request;
        try { request = e.TryGetWebMessageAsString(); }
        catch (ArgumentException) { return; }
        if (request == "synced" || request == "sync-failed") {
            if (flushed != null) flushed.TrySetResult(request == "synced");
            return;
        }
        if (request == "settings") {
            CoreWebView2.PostWebMessageAsJson(json.Serialize(new {
                command = Path.Combine(Program.Root, @"runtime\python.exe"),
                args = new[] { "-B", "-s", "-X", "utf8", Path.Combine(Program.Root, "studio_stdio.py") }
            }));
            return;
        }
        if (Program.Check) return;
        if (request == "folder") { BeginInvoke(openProject); return; }
        string name = request == "codex" ? "Codex" :
                      request == "claude" ? "Claude Code" :
                      request == "cursor" ? "Cursor" : null;
        if (name == null || registering) return;
        registering = true;
        BeginInvoke(new Action(async delegate {
            string reply = "cancelled";
            try {
                if (MessageBox.Show(parent,
                    "向当前用户的 " + name + " 注册 deeptelecom？\n\n此客户端将能够读取和修改本机项目、运行仿真并导出结果。关闭 Studio 窗口后仍可调用。",
                    Program.Title, MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) == DialogResult.Yes)
                {
                    using (var setup = Process.Start(Program.Python("studio_setup.py " + request))) {
                        setup.StandardInput.Close();
                        var result = setup.StandardOutput.ReadToEndAsync();
                        var error = setup.StandardError.ReadToEndAsync();
                        await Task.WhenAll(result, error);
                        reply = result.Result.Trim();
                    }
                }
            } catch (Exception) { reply = "manual"; }
            finally {
                registering = false;
                if (!IsDisposed) CoreWebView2.PostWebMessageAsJson(json.Serialize(new { client = request, status = reply }));
            }
        }));
    }

    public async Task<bool> Flush()
    {
        // Wait for acknowledgement of the last edit, including edits made just before closing.
        flushed = new TaskCompletionSource<bool>();
        await CoreWebView2.ExecuteScriptAsync(
            "void (async () => { let saved = false; try {" +
            "for (let attempt = 0; attempt < 10; ++attempt) {" +
            "if (await globalThis.studioFlushProject?.()) { saved = true; break }" +
            "await new Promise(resolve => setTimeout(resolve, 180)) }" +
            "} finally { window.chrome.webview.postMessage(saved ? 'synced' : 'sync-failed') } })()");
        return await Task.WhenAny(flushed.Task, Task.Delay(5500)) == flushed.Task && flushed.Task.Result;
    }

    public async Task Probe()
    {
        // One fixed, reversible UI action in a --check project. No external script input.
        string result = await CoreWebView2.ExecuteScriptAsync(
            "(() => { const snap = document.querySelector('[data-tool-id=snap]');" +
            "const name = document.querySelector('[data-testid=project-name]').textContent;" +
            "const before = snap.getAttribute('aria-pressed') === 'true';" +
            "snap.click(); return {name, before}; })()");
        File.WriteAllText(Program.Output("desktop-probe.json"), result);
    }

    public async Task Check()
    {
        // Fixed readback only. No debug port or arbitrary script bridge is exposed.
        const string status = "document.querySelector('[data-testid=mcp-control][data-status=ready]') !== null";
        int loops = 0;
        while (await CoreWebView2.ExecuteScriptAsync(status) != "true") {
            if (++loops > 160) throw new TimeoutException("MCP control was not ready in WebView2.");
            await Task.Delay(250);
        }
        await CoreWebView2.ExecuteScriptAsync(
            "fetch('/api/experiments/algorithms',{method:'POST',headers:{'X-Studio':'1','Content-Type':'application/json'}," +
            "body:JSON.stringify({action:'list',projectId:'main'})}).then(r=>r.json()).then(x=>window.__dtReviewReady=x.canApprove===true)");
        loops = 0;
        while (await CoreWebView2.ExecuteScriptAsync("window.__dtReviewReady===true") != "true") {
            if (++loops > 50) throw new TimeoutException("Desktop authorization channel unavailable.");
            await Task.Delay(200);
        }
        await Task.Delay(900);
        using (var image = File.Create(Program.Output("desktop-window.png"))) {
            await CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, image);
        }
        await CoreWebView2.ExecuteScriptAsync("document.querySelector('[data-testid=mcp-control]').click()");
        loops = 0;
        while (await CoreWebView2.ExecuteScriptAsync(
            "Boolean(document.querySelector('[data-testid=mcp-config]')?.value.includes('studio_stdio.py'))") != "true")
        {
            if (++loops > 80) throw new TimeoutException("MCP settings were not displayed.");
            await Task.Delay(100);
        }
        using (var image = File.Create(Program.Output("desktop-settings.png"))) {
            await CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, image);
        }
        await CoreWebView2.ExecuteScriptAsync("document.querySelector('[data-testid=mcp-close]').click()");
        File.WriteAllText(Program.Output("desktop-check.json"), json.Serialize(new {
            url = address, sdkVersion = Program.Version,
            webview = CoreWebView2.Environment.BrowserVersionString, mcpSettings = true, algorithmReview = true
        }));
    }
}
