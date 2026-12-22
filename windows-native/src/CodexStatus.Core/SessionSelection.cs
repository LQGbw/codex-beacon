using System.Text.Json;

namespace CodexStatus.Core;

public sealed class SessionSelection
{
    private readonly Dictionary<(string, string), bool> _sources = new();

    private bool IsMain(AgentStatusSnapshot session, string home)
    {
        if (session.Provider == "antigravity") return true;
        if (session.Source == "exec") return false;
        var filename = session.Metadata?.GetValueOrDefault("transcriptPath");
        if (string.IsNullOrWhiteSpace(filename)) return true;
        try
        {
            if (filename.StartsWith(@"\\?\")) filename = filename[4..];
            var path = Path.GetFullPath(filename);
            var root = Path.GetFullPath(Path.Combine(home, "sessions")).TrimEnd(Path.DirectorySeparatorChar)
                + Path.DirectorySeparatorChar;
            if (!path.StartsWith(root, StringComparison.OrdinalIgnoreCase)) return true;
            var key = (path, session.SessionId);
            if (_sources.TryGetValue(key, out var main)) return main;
            using var stream = File.Open(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            using var reader = new StreamReader(stream);
            using var doc = JsonDocument.Parse(reader.ReadLine() ?? "{}");
            var header = doc.RootElement;
            if (!header.TryGetProperty("type", out var type) || type.GetString() != "session_meta"
                || !header.TryGetProperty("payload", out var meta)
                || !meta.TryGetProperty("id", out var id) || id.GetString() != session.SessionId)
                return true;
            main = !meta.TryGetProperty("source", out var source)
                || (source.ValueKind != JsonValueKind.Object &&
                    (source.ValueKind != JsonValueKind.String || source.GetString() != "exec"));
            _sources[key] = main;
            return main;
        }
        catch (IOException) { return true; }
        catch (UnauthorizedAccessException) { return true; }
        catch (ArgumentException) { return true; }
        catch (JsonException) { return true; }
    }

    public List<AgentStatusSnapshot> Candidates(IEnumerable<AgentStatusSnapshot> sessions, string home) =>
        sessions.GroupBy(s => s.ConversationKey, StringComparer.OrdinalIgnoreCase)
            .Select(g => g.MaxBy(s => s.UpdatedAt)!).Where(s => IsMain(s, home))
            .OrderByDescending(s => s.UpdatedAt).ToList();

    public List<AgentStatusSnapshot> Select(IEnumerable<AgentStatusSnapshot> sessions,
        CodexStatusSettings settings, IReadOnlyDictionary<string, string[]> questions,
        DateTimeOffset? timestamp = null, IReadOnlyDictionary<string, ReadReceipt?>? receipts = null)
    {
        var now = timestamp ?? DateTimeOffset.UtcNow;
        var visible = new List<AgentStatusSnapshot>();
        int completed = 0;
        foreach (var original in Candidates(sessions, settings.CodexHomePath))
        {
            var receipt = original.Provider == "codex" ? receipts?.GetValueOrDefault(original.ConversationKey) : null;
            var age = now - original.UpdatedAt;
            bool expired = age > TimeSpan.FromMinutes(Math.Max(1, settings.StaleAfterMinutes));
            // An old unread marker is not new activity. Keep the existing recency boundary.
            if (expired) continue;
            var row = original.Clone();
            if (expired && StatusAggregator.IsActive(row))
            {
                row.State = AgentDisplayState.Stale;
                row.WaitingOnApproval = false;
            }
            bool needsAction = row.WaitingOnApproval || row.State == AgentDisplayState.WaitingForApproval
                || (!expired && questions.TryGetValue(row.ConversationKey, out var prompts) && prompts.Length > 0);
            bool running = StatusAggregator.IsActive(row) && row.State != AgentDisplayState.Unknown;
            if (receipt?.Unread == false && !running && !needsAction) continue;
            // Read receipts narrow the recent list; they must not expand it into history.
            if (!needsAction && (row.State is AgentDisplayState.Done or AgentDisplayState.Failed
                || (row.Provider == "antigravity" && row.State == AgentDisplayState.Idle)))
            {
                if (++completed > 5) continue;
            }
            visible.Add(row);
        }
        return visible.OrderByDescending(s => s.WaitingOnApproval || s.State == AgentDisplayState.WaitingForApproval)
            .ThenByDescending(s => questions.ContainsKey(s.ConversationKey) && s.State != AgentDisplayState.Stale)
            .ThenByDescending(StatusAggregator.IsActive).ThenByDescending(s => s.UpdatedAt).ToList();
    }
}
