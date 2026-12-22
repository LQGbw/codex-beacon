using System.Text.Json;

namespace CodexStatus.Core;

// Observes the documented hook contract. It never emits a permission decision.
public static class AntigravityHookReducer
{
    public static AgentStatusSnapshot? Reduce(JsonElement input, AgentStatusSnapshot? existing = null,
        DateTimeOffset? now = null)
    {
        string? Text(JsonElement e, string key) => e.ValueKind == JsonValueKind.Object
            && e.TryGetProperty(key, out var value) && value.ValueKind == JsonValueKind.String ? value.GetString() : null;
        var id = Text(input, "conversationId");
        if (!Guid.TryParseExact(id, "D", out _)) return null;
        var parent = Text(input, "rootConversationId");
        if (!string.IsNullOrEmpty(parent) && !string.Equals(parent, id, StringComparison.OrdinalIgnoreCase)) return null;
        var eventName = Text(input, "hookEventName");
        if (eventName is not ("SessionStart" or "PreInvocation" or "PostInvocation" or "PreToolUse" or "PostToolUse" or "Stop")) return null;
        var timestamp = now ?? DateTimeOffset.UtcNow;
        var row = existing is { Provider: "antigravity" } && existing.SessionId == id
            ? existing.Clone() : new AgentStatusSnapshot { StartedAt = timestamp };
        row.Provider = row.Source = "antigravity";
        row.SessionId = id!;
        row.Backend = "hooks";
        row.UpdatedAt = timestamp;
        row.LastHookEventName = eventName;
        row.Cwd = Text(input, "cwd") ?? row.Cwd;
        row.RepoName = PathHelpers.GetRepoName(row.Cwd);
        row.Model = Text(input, "modelName") ?? row.Model;
        row.Title ??= Clean(Text(input, "lastUserInput"), 80);
        row.WaitingOnApproval = false;
        row.Error = null;
        var tool = input.TryGetProperty("toolCall", out var call) ? Text(call, "name") : null;
        var callId = Text(call, "id");
        row.PayloadFields = new() { ["provider"] = "Antigravity", ["hook_event"] = eventName };
        row.ToolName = tool;
        if (eventName == "SessionStart")
        {
            row.State = AgentDisplayState.SessionStarted;
            row.CompletedAt = null;
            ClearQuestion(row);
        }
        else if (eventName == "PreInvocation")
        {
            if (existing is null || existing.CompletedAt is not null) row.StartedAt = timestamp;
            row.CompletedAt = null;
            row.State = row.PendingQuestions.Length > 0 ? AgentDisplayState.WaitingForInput : AgentDisplayState.Thinking;
        }
        else if (eventName == "PostInvocation")
            row.State = row.PendingQuestions.Length > 0 ? AgentDisplayState.WaitingForInput : AgentDisplayState.ProcessingResult;
        else if (eventName == "PreToolUse")
        {
            row.CompletedAt = null;
            row.State = tool switch
            {
                "run_command" => AgentDisplayState.RunningCommand,
                "write_file" or "edit_file" => AgentDisplayState.EditingFiles,
                "search_web" => AgentDisplayState.SearchingWeb,
                "invoke_subagent" => AgentDisplayState.RunningAgent,
                _ => AgentDisplayState.UsingMcpTool
            };
            if (tool == "ask_question" && callId is not null && call.TryGetProperty("args", out var args)
                && args.TryGetProperty("questions", out var questions) && questions.ValueKind == JsonValueKind.Array)
            {
                row.PendingQuestions = questions.EnumerateArray().Select(q => Clean(Text(q, "question"), 300))
                    .Where(q => !string.IsNullOrWhiteSpace(q)).Select(q => q!).Take(20).ToArray();
                row.PendingQuestionCallId = callId;
            }
            if (row.PendingQuestions.Length > 0) row.State = AgentDisplayState.WaitingForInput;
        }
        else if (eventName == "PostToolUse")
        {
            // Match the exact completed call. Other tool completions must not dismiss a question.
            callId ??= Text(input, "id");
            if (callId is not null && callId == row.PendingQuestionCallId) ClearQuestion(row);
            row.State = row.PendingQuestions.Length > 0 ? AgentDisplayState.WaitingForInput : AgentDisplayState.ProcessingResult;
        }
        else if (eventName == "Stop")
        {
            var error = Clean(Text(input, "error"), 300);
            bool idle = input.TryGetProperty("fullyIdle", out var fullyIdle) && fullyIdle.ValueKind == JsonValueKind.True;
            if (!string.IsNullOrWhiteSpace(error))
            {
                row.State = AgentDisplayState.Failed;
                row.Error = error;
                row.CompletedAt = timestamp;
                ClearQuestion(row);
            }
            else if (idle)
            {
                row.State = AgentDisplayState.Done;
                row.CompletedAt = timestamp;
                ClearQuestion(row);
            }
            else
                row.State = row.PendingQuestions.Length > 0 ? AgentDisplayState.WaitingForInput : AgentDisplayState.RunningAgent;
        }
        row.Label = "Antigravity";
        row.Detail = row.PendingQuestions.Length > 0 ? string.Join(" · ", row.PendingQuestions) : tool;
        return row;
    }

    private static void ClearQuestion(AgentStatusSnapshot row)
    {
        row.PendingQuestions = [];
        row.PendingQuestionCallId = null;
    }

    private static string? Clean(string? text, int limit)
    {
        if (string.IsNullOrWhiteSpace(text)) return null;
        text = SecretRedactor.Redact(text.ReplaceLineEndings(" ").Trim())!;
        return text.Length > limit ? text[..limit] + "…" : text;
    }
}
