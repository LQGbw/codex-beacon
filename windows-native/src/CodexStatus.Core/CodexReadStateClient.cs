using System.Diagnostics;
using System.Text.Json;

namespace CodexStatus.Core;

public sealed record ReadReceipt(string Revision, bool Unread);
public sealed class ReadStateRequestException(string message) : IOException(message);

public sealed class CodexReadStateClient : IAsyncDisposable
{
    private readonly Process _process;
    private readonly SemaphoreSlim _gate = new(1);
    private int _requestId;

    private CodexReadStateClient(Process process) => _process = process;

    public static async Task<CodexReadStateClient> ConnectAsync(string home, string? executable = null,
        CancellationToken cancellationToken = default)
    {
        cancellationToken.ThrowIfCancellationRequested();
        executable ??= FindExecutable();
        var start = new ProcessStartInfo(executable)
        {
            UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            StandardInputEncoding = new System.Text.UTF8Encoding(false),
            StandardOutputEncoding = new System.Text.UTF8Encoding(false),
            StandardErrorEncoding = new System.Text.UTF8Encoding(false)
        };
        start.ArgumentList.Add("app-server");
        start.Environment["CODEX_HOME"] = home;
        var process = Process.Start(start) ?? throw new IOException("无法启动 Codex 本地接口。");
        process.ErrorDataReceived += (_, _) => { };
        process.BeginErrorReadLine();
        var client = new CodexReadStateClient(process);
        using var registration = cancellationToken.Register(client.Stop);
        try
        {
            await client.CallAsync("initialize", new
            {
                clientInfo = new { name = "codex_beacon", version = "2.3.0" },
                capabilities = new { experimentalApi = true }
            });
            await process.StandardInput.WriteLineAsync("{\"method\":\"initialized\",\"params\":{}}");
            await process.StandardInput.FlushAsync();
            return client;
        }
        catch { await client.DisposeAsync(); throw; }
    }

    private static string FindExecutable()
    {
        var folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "OpenAI", "Codex", "bin");
        if (Directory.Exists(folder))
        {
            var executable = Directory.EnumerateFiles(folder, "codex.exe", SearchOption.AllDirectories)
                .OrderByDescending(File.GetLastWriteTimeUtc).FirstOrDefault();
            if (executable is not null) return executable;
        }
        throw new IOException("请先安装支持已读状态接口的 Codex 桌面端。");
    }

    private async Task<JsonElement> CallAsync(string method, object parameters)
    {
        await _gate.WaitAsync();
        try
        {
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(10));
            int id = ++_requestId;
            var request = JsonSerializer.Serialize(new { id, method, @params = parameters });
            await _process.StandardInput.WriteLineAsync(request.AsMemory(), timeout.Token);
            await _process.StandardInput.FlushAsync(timeout.Token);
            while (true)
            {
                var line = await _process.StandardOutput.ReadLineAsync(timeout.Token)
                    ?? throw new IOException("Codex 本地接口已关闭。");
                using var doc = JsonDocument.Parse(line);
                var response = doc.RootElement;
                if (!response.TryGetProperty("id", out var responseId) ||
                    responseId.ValueKind != JsonValueKind.Number || responseId.GetInt32() != id) continue;
                if (response.TryGetProperty("error", out var error))
                    throw new ReadStateRequestException(error.GetProperty("message").GetString() ?? "Codex 接口请求失败。");
                return response.GetProperty("result").Clone();
            }
        }
        finally { _gate.Release(); }
    }

    private static ReadReceipt? Receipt(JsonElement result)
    {
        if (!result.TryGetProperty("readState", out var state) || state.ValueKind != JsonValueKind.Object)
            return null;
        return new ReadReceipt(state.GetProperty("revision").GetString()!,
            state.TryGetProperty("firstUnread", out var unread) && unread.ValueKind != JsonValueKind.Null);
    }

    public async Task<ReadReceipt?> ReadAsync(string id) =>
        Receipt(await CallAsync("thread/read", new { threadId = id, includeTurns = false }));

    public async Task<ReadReceipt> MarkReadAsync(string id, string revision) =>
        Receipt(await CallAsync("thread/readState/update", new
        {
            threadId = id, expectedRevision = revision, operation = new { type = "read" }
        })) ?? throw new IOException("此对话暂不支持持久化已读状态。");

    public void Stop()
    {
        try { if (!_process.HasExited) _process.Kill(); }
        catch (InvalidOperationException) { }
        catch (System.ComponentModel.Win32Exception) { }
    }

    public async ValueTask DisposeAsync()
    {
        _process.StandardInput.Close();
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(2));
        try { await _process.WaitForExitAsync(timeout.Token); }
        catch (OperationCanceledException) { if (!_process.HasExited) _process.Kill(); }
        _process.Dispose();
    }
}
