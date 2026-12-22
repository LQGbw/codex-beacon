using System.Diagnostics;
using System.Net.Http.Json;
using System.Text.Json;

namespace CodexStatus.Core;

public sealed class AntigravityLiveClient
{
    private readonly HttpClient _http = new(new HttpClientHandler { UseProxy = false, AllowAutoRedirect = false }) { Timeout = TimeSpan.FromSeconds(2) };
    public async Task<List<AgentStatusSnapshot>> ReadAsync()
    {
        var directory = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".gemini", "antigravity", "daemon");
        var rows = new List<AgentStatusSnapshot>();
        if (!Directory.Exists(directory)) return rows;
        foreach (var file in Directory.EnumerateFiles(directory, "hub_*.json").OrderByDescending(File.GetLastWriteTimeUtc))
        {
            try
            {
                using var hub = JsonDocument.Parse(await File.ReadAllTextAsync(file));
                var h = hub.RootElement;
                using var process = Process.GetProcessById(h.GetProperty("pid").GetInt32());
                if (process.HasExited) continue;
                var port = h.GetProperty("httpPort").GetInt32();
                if (port is < 1 or > 65535) continue;
                string? cursor = null;
                for (int page = 0; page < 20; page++)
                {
                    using var request = new HttpRequestMessage(HttpMethod.Post, $"http://127.0.0.1:{port}/product.v1.ConversationService/ListConversations");
                    request.Headers.Add("Connect-Protocol-Version", "1");
                    request.Headers.Add("x-antigravity-csrf-token", h.GetProperty("csrfToken").GetString());
                    request.Content = JsonContent.Create(new {pageSize=100, includeArchived=false, pageToken=cursor});
                    using var response = await _http.SendAsync(request);
                    response.EnsureSuccessStatusCode();
                    using var doc = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
                    foreach (var item in doc.RootElement.GetProperty("conversations").EnumerateArray())
                        if (Parse(item) is {} row) rows.Add(row);
                    cursor = doc.RootElement.TryGetProperty("nextPageToken", out var next) ? next.GetString() : null;
                    if (string.IsNullOrEmpty(cursor)) break;
                }
            }
            catch (Exception e) when (e is IOException or JsonException or HttpRequestException or TaskCanceledException or ArgumentException or InvalidOperationException or KeyNotFoundException or System.ComponentModel.Win32Exception) { }
        }
        return rows.GroupBy(r => r.ConversationKey).Select(g => g.MaxBy(r => r.UpdatedAt)!).ToList();
    }

    public static AgentStatusSnapshot? Parse(JsonElement item)
    {
        static string? Text(JsonElement e,string key) => e.ValueKind == JsonValueKind.Object && e.TryGetProperty(key,out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;
        var id = Text(item,"id");
        if (!Guid.TryParseExact(id,"D",out var parsedId)) return null;
        item.TryGetProperty("metadata",out var metadata);
        item.TryGetProperty("annotations",out var annotations);
        if (!string.IsNullOrEmpty(Text(metadata,"parentConversationId"))) return null;
        if (annotations.ValueKind == JsonValueKind.Object && annotations.TryGetProperty("archived",out var archived) && archived.ValueKind == JsonValueKind.True) return null;
        if (!item.TryGetProperty("state",out var state)) return null;
        if (!DateTimeOffset.TryParse(Text(state,"updateTime"),out var updated)) return null;
        var runState = Text(state,"runState");
        if (runState is not ("RUN_STATE_RUNNING" or "RUN_STATE_CANCELLING" or "RUN_STATE_IDLE")) return null;
        var running = runState is "RUN_STATE_RUNNING" or "RUN_STATE_CANCELLING";
        var title = Text(annotations,"title");
        if (string.IsNullOrWhiteSpace(title)) title = Text(state,"summary");
        return new AgentStatusSnapshot { Provider="antigravity",Source="antigravity",Backend="live-api",SessionId=parsedId.ToString("D"),Title=title,
            RepoName="Antigravity",State=running ? AgentDisplayState.Running : AgentDisplayState.Idle,
            UpdatedAt=updated,StartedAt=updated,Label="Antigravity",Detail=running ? "运行中" : "空闲" };
    }
}
