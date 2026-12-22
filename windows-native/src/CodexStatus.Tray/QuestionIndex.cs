using System.IO;
using System.Text.Json;
using CodexStatus.Core;

namespace CodexStatus.Tray;

internal sealed class QuestionIndex
{
    private sealed class Cursor
    {
        public long Offset;
        public Dictionary<(string, int), string> Questions { get; } = new();
    }

    private readonly Dictionary<string, Cursor> files = new(StringComparer.OrdinalIgnoreCase);

    public Dictionary<string, string[]> Read(IEnumerable<AgentStatusSnapshot> sessions, string home)
    {
        var result = new Dictionary<string, string[]>();
        var root = Path.GetFullPath(Path.Combine(home, "sessions")).TrimEnd('\\') + "\\";
        foreach (var session in sessions)
        {
            if (session.Provider != "codex") continue;
            try
            {
                var path = session.Metadata?.GetValueOrDefault("transcriptPath");
                if (path is null || !Guid.TryParse(session.SessionId, out _)) continue;
                if (path.StartsWith(@"\\?\")) path = path[4..];
                path = Path.GetFullPath(path);
                if (!path.StartsWith(root, StringComparison.OrdinalIgnoreCase) ||
                    !Path.GetFileName(path).EndsWith(session.SessionId + ".jsonl", StringComparison.OrdinalIgnoreCase)) continue;
                using var stream = File.Open(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
                if (!files.TryGetValue(path, out var cursor) || stream.Length < cursor.Offset)
                    files[path] = cursor = new Cursor();
                var end = stream.Length;
                if (end > cursor.Offset)
                {
                    stream.Position = end - 1;
                    if (stream.ReadByte() == 10)
                    {
                        stream.Position = cursor.Offset;
                        using var reader = new StreamReader(stream);
                        while (reader.ReadLine() is {} line) Apply(line, cursor);
                        cursor.Offset = end;
                    }
                }
                if (cursor.Questions.Count > 0) result[session.ConversationKey] = cursor.Questions.Values.ToArray();
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
            catch (ArgumentException) { }
        }
        return result;
    }

    private static void Apply(string line, Cursor cursor)
    {
        bool mentionsQuestion = line.Contains("request_user_input_async") || line.Contains("send_user_message_question_reply");
        if (!mentionsQuestion && (cursor.Questions.Count == 0 || !line.Contains("\"user\""))) return;
        try
        {
            using var doc = JsonDocument.Parse(line);
            var root = doc.RootElement;
            if (root.GetProperty("type").GetString() != "response_item") return;
            var p = root.GetProperty("payload");
            var type = p.GetProperty("type").GetString();
            if (type == "function_call" && p.GetProperty("name").GetString() == "request_user_input_async")
            {
                using var args = JsonDocument.Parse(p.GetProperty("arguments").GetString()!);
                int i = 0;
                var call = p.GetProperty("call_id").GetString()!;
                foreach (var q in args.RootElement.GetProperty("questions").EnumerateArray())
                    cursor.Questions[(call, i++)] = q.GetProperty("title").GetString() ?? "待回答问题";
            }
            else if (type == "message" && p.GetProperty("role").GetString() == "user")
            {
                const string start = "<send_user_message_question_reply>", stop = "</send_user_message_question_reply>";
                // A later user prompt supersedes an unanswered historical card. A structured
                // reply, however, resolves only the individual question IDs that it carries.
                var content = p.GetProperty("content");
                bool ordinaryPrompt = false;
                bool structuredReply = false;
                foreach (var part in content.EnumerateArray())
                {
                    if (!part.TryGetProperty("text", out var text)) continue;
                    var body = text.GetString()?.Trim();
                    if (string.IsNullOrWhiteSpace(body)) continue;
                    if (!body.StartsWith(start))
                    {
                        ordinaryPrompt |= !body.StartsWith('<');
                        continue;
                    }
                    structuredReply = true;
                    if (!body.EndsWith(stop)) continue;
                    using var answers = JsonDocument.Parse(body[start.Length..^stop.Length]);
                    foreach (var answer in answers.RootElement.EnumerateArray())
                    {
                        using var key = JsonDocument.Parse(answer.GetProperty("questionItemId").GetString()!);
                        var id = key.RootElement;
                        if (id.GetArrayLength() == 3 && id[0].GetString() == "request_user_input_async")
                            cursor.Questions.Remove((id[1].GetString()!, id[2].GetInt32()));
                    }
                }
                if (ordinaryPrompt && !structuredReply) cursor.Questions.Clear();
            }
        }
        catch (Exception e) when (e is JsonException or KeyNotFoundException or InvalidOperationException or ArgumentException or FormatException) { }
    }
}
