using System.Text;
using System.Text.Json;
using CodexStatus.Core;

if (args is ["--install-antigravity"])
{
    try
    {
        AntigravityHookInstaller.Install(AntigravityHookInstaller.DefaultConfigPath, Environment.ProcessPath!);
        Console.WriteLine("Antigravity 状态钩子已安装。");
        return 0;
    }
    catch (Exception error) { Console.Error.WriteLine(error.Message); return 1; }
}

if (args is ["--antigravity"])
{
    Console.InputEncoding = Encoding.UTF8;
    try
    {
        var agSettings = SettingsStore.Load();
        var directory = Path.Combine(agSettings.StateDirectory, "antigravity");
        using var doc = JsonDocument.Parse((await Console.In.ReadToEndAsync()).TrimStart('\uFEFF'));
        var input = doc.RootElement;
        if (!input.TryGetProperty("conversationId", out var value)
            || value.ValueKind != JsonValueKind.String || !Guid.TryParseExact(value.GetString(), "D", out var id)) return 0;
        var path = StateFileNames.GetSessionPath(directory, id.ToString("D"));
        // Serialize events for one conversation, avoiding lost question/answer transitions.
        using var mutex = new System.Threading.Mutex(false, @"Local\CodexBeacon.Antigravity." + id.ToString("N"));
        bool acquired;
        try { acquired = mutex.WaitOne(TimeSpan.FromSeconds(2)); }
        catch (System.Threading.AbandonedMutexException) { acquired = true; }
        if (!acquired) return 0;
        try
        {
            var row = AntigravityHookReducer.Reduce(input, AtomicJsonFile.Read<AgentStatusSnapshot>(path));
            if (row is not null) AtomicJsonFile.Write(path, row);
        }
        finally { mutex.ReleaseMutex(); }
    }
    catch (Exception) { /* Monitoring must not change the agent's permission or execution flow. */ }
    finally { Console.WriteLine("{}"); }
    return 0;
}

if (args is ["--install"])
{
    try
    {
        var tray = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "CodexStatus.Tray", "CodexStatus.Tray.exe"));
        if (!File.Exists(tray)) throw new FileNotFoundException("Missing tray application", tray);
        var result = CodexHookInstaller.Install(SettingsStore.Load().CodexHomePath, Environment.ProcessPath!, reviewExecutable: tray);
        Console.WriteLine(result.HooksPath);
        return 0;
    }
    catch (Exception error)
    {
        Console.Error.WriteLine(error.Message);
        return 1;
    }
}

Console.InputEncoding = Encoding.UTF8;

var arguments = CommandLineOptions.Parse(args);
var settings = SettingsStore.Load();
var stateDirectory = arguments.StateDirectory
    ?? settings.StateDirectory
    ?? PathHelpers.GetDefaultStateDirectory(PathHelpers.ResolveCodexHomePath());

try
{
    Directory.CreateDirectory(stateDirectory);
    var stdin = await Console.In.ReadToEndAsync();
    if (string.IsNullOrWhiteSpace(stdin))
    {
        return 0;
    }

    stdin = stdin.TrimStart('\uFEFF');
    using var document = JsonDocument.Parse(stdin);
    var eventName = GetString(document.RootElement, "hook_event_name", "hookEventName", "event_name", "eventName")
        ?? arguments.EventName;
    var sessionId = GetString(document.RootElement, "session_id", "sessionId") ?? "unknown";
    var sessionPath = StateFileNames.GetSessionPath(stateDirectory, sessionId);
    var existing = AtomicJsonFile.Read<AgentStatusSnapshot>(sessionPath);

    var snapshot = HookEventReducer.Reduce(
        document,
        existing,
        eventName,
        new StatusReducerOptions
        {
            HideCommandText = settings.HideCommandText,
            RedactSecrets = settings.RedactSecrets
        });

    AtomicJsonFile.Write(StateFileNames.GetSessionPath(stateDirectory, snapshot.SessionId), snapshot);
    StatusAggregator.WriteAggregate(stateDirectory);
    StatusEventLog.AppendEvent(stateDirectory, snapshot);
}
catch (Exception exception)
{
    try
    {
        StatusEventLog.AppendLog(stateDirectory, $"hook error: {exception}");
    }
    catch
    {
        // The hook must not break Codex even if local logging fails.
    }

    if (arguments.Debug)
    {
        Console.Error.WriteLine(exception);
    }
}

return 0;

static string? GetString(JsonElement element, params string[] names)
{
    if (element.ValueKind != JsonValueKind.Object)
    {
        return null;
    }

    foreach (var name in names)
    {
        if (element.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.String)
        {
            return value.GetString();
        }
    }

    return null;
}

internal sealed class CommandLineOptions
{
    public string? EventName { get; private init; }
    public string? StateDirectory { get; private init; }
    public bool Debug { get; private init; }

    public static CommandLineOptions Parse(string[] args)
    {
        string? eventName = null;
        string? stateDirectory = null;
        var debug = false;

        for (var index = 0; index < args.Length; index++)
        {
            var argument = args[index];
            switch (argument)
            {
                case "--event" when index + 1 < args.Length:
                    eventName = args[++index];
                    break;
                case "--state-dir" when index + 1 < args.Length:
                    stateDirectory = args[++index];
                    break;
                case "--debug":
                    debug = true;
                    break;
            }
        }

        return new CommandLineOptions
        {
            EventName = eventName,
            StateDirectory = stateDirectory,
            Debug = debug
        };
    }
}
