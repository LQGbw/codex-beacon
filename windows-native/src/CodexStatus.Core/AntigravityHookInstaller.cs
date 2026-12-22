using System.Text.Json.Nodes;

namespace CodexStatus.Core;

public static class AntigravityHookInstaller
{
    public const string HookName = "codex-beacon-antigravity";
    public static string DefaultConfigPath => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".gemini", "config", "hooks.json");

    public static bool Install(string configPath, string executable)
    {
        executable = Path.GetFullPath(executable);
        if (!File.Exists(executable)) throw new FileNotFoundException("找不到会话灯钩子程序。", executable);
        if (executable.IndexOfAny(['"', '%', '\r', '\n']) >= 0) throw new ArgumentException("钩子安装路径含有不支持的字符。");
        var existed = File.Exists(configPath);
        var root = existed ? JsonNode.Parse(File.ReadAllText(configPath)) as JsonObject : new JsonObject();
        if (root is null) throw new IOException("Antigravity hooks.json 格式不正确，未做修改。");
        JsonObject Handler() => new() { ["type"] = "command", ["command"] = $"\"{executable}\" --antigravity", ["timeout"] = 5 };
        var hook = new JsonObject { ["enabled"] = true };
        foreach (var name in new[] { "SessionStart", "PreInvocation", "PostInvocation", "Stop" })
            hook[name] = new JsonArray(Handler());
        foreach (var name in new[] { "PreToolUse", "PostToolUse" })
            hook[name] = new JsonArray(new JsonObject { ["matcher"] = "*", ["hooks"] = new JsonArray(Handler()) });
        if (JsonNode.DeepEquals(root[HookName], hook)) return false;
        if (existed) File.Copy(configPath, configPath + ".beacon-backup-" + Guid.NewGuid().ToString("N"));
        root[HookName] = hook;
        AtomicJsonFile.Write(configPath, root);
        return true;
    }
}
