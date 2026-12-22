using System.Globalization;
using System.IO;
using System.Text.Json;
using CodexStatus.Core;

namespace CodexStatus.Tray;

internal sealed class SessionTitles
{
    private Dictionary<string, string> _names = new(StringComparer.OrdinalIgnoreCase);
    private string? _path;
    private DateTime _modified;
    private DateTime _nextCheck;
    public void Refresh(string home)
    {
        if (DateTime.UtcNow < _nextCheck) return;
        _nextCheck = DateTime.UtcNow.AddSeconds(3);
        var path = Path.Combine(home, "session_index.jsonl");
        try
        {
            var modified = File.GetLastWriteTimeUtc(path);
            if (_path == path && modified == _modified) return;
            using var stream = File.Open(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            using var reader = new StreamReader(stream);
            var names = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            while (reader.ReadLine() is {} line)
            {
                try
                {
                    using var entry = JsonDocument.Parse(line);
                    var root = entry.RootElement;
                    if (root.ValueKind == JsonValueKind.Object && root.TryGetProperty("id", out var id)
                        && root.TryGetProperty("thread_name", out var name) && id.ValueKind == JsonValueKind.String
                        && name.ValueKind == JsonValueKind.String && !string.IsNullOrWhiteSpace(name.GetString()))
                        names[id.GetString()!] = name.GetString()!.ReplaceLineEndings(" ").Trim();
                }
                catch (JsonException) { }
            }
            _names = names;
            _path = path;
            _modified = modified;
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    public string Label(AgentStatusSnapshot session, bool compact = false)
    {
        var project = session.RepoName ?? PathHelpers.GetRepoName(session.Cwd) ?? (session.Provider == "antigravity" ? "Antigravity" : "Codex");
        if (compact) project = Shorten(project, 12);
        string? title = session.Provider == "antigravity" ? session.Title : _names.GetValueOrDefault(session.SessionId);
        if (string.IsNullOrWhiteSpace(title))
            title = "未命名对话 · " + session.SessionId[..Math.Min(6, session.SessionId.Length)];
        return (compact && session.Provider == "antigravity" ? "A · " : "") + project + " · " + (compact ? Shorten(title, 3) : title);
    }

    private static string Shorten(string value, int limit)
    {
        var starts = StringInfo.ParseCombiningCharacters(value);
        return starts.Length > limit ? value[..starts[limit]] + "…" : value;
    }
}
