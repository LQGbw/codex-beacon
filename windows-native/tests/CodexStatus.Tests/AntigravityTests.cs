using System.Text.Json;
using System.Text.Json.Nodes;
using CodexStatus.Core;

namespace CodexStatus.Tests;

public sealed class AntigravityTests
{
    private const string Id = "11111111-1111-4111-8111-111111111111";
    private static AgentStatusSnapshot? Event(string type, AgentStatusSnapshot? prior = null, object? tool = null,
        bool fullyIdle = false, string? root = null, string? error = null) =>
        AntigravityHookReducer.Reduce(JsonSerializer.SerializeToElement(new {
            hookEventName = type, conversationId = Id, rootConversationId = root ?? Id,
            cwd = @"D:\示例项目", modelName = "test-model", lastUserInput = "测试中文对话",
            toolCall = tool, fullyIdle, error }), prior);

    [Fact]
    public void QuestionRemainsUntilItsOwnToolCompletes()
    {
        var ask = new { id = "question-1", name = "ask_question", args = new {
            questions = new[] { new { question = "选择哪种方案？" }, new { question = "何时完成？" } } } };
        var row = Event("PreToolUse", tool: ask)!;
        Assert.Equal(AgentDisplayState.WaitingForInput, row.State);
        Assert.Equal(2, row.PendingQuestions.Length);
        Assert.False(row.WaitingOnApproval);
        row = Event("PostToolUse", row, new { id = "other", name = "read_file" })!;
        Assert.Equal(2, row.PendingQuestions.Length);
        row = Event("PostToolUse", row, ask)!;
        Assert.Empty(row.PendingQuestions);
        Assert.Equal(AgentDisplayState.ProcessingResult, row.State);
    }

    [Fact]
    public void BackgroundTasksPreventPrematureCompletion()
    {
        var row = Event("PreToolUse", tool: new { id = "run", name = "run_command" })!;
        Assert.Equal(AgentDisplayState.RunningCommand, row.State);
        row = Event("Stop", row, fullyIdle: false)!;
        Assert.Equal(AgentDisplayState.RunningAgent, row.State);
        Assert.Null(row.CompletedAt);
        row = Event("Stop", row, fullyIdle: true)!;
        Assert.Equal(AgentDisplayState.Done, row.State);
        Assert.NotNull(row.CompletedAt);
        row = Event("PreInvocation", row)!;
        Assert.Equal(AgentDisplayState.Thinking, row.State);
        Assert.Null(row.CompletedAt);
    }

    [Fact]
    public void ChildAndUnknownEventsAreNotAdded()
    {
        Assert.Null(Event("SessionStart", root: "22222222-2222-4222-8222-222222222222"));
        Assert.Null(Event("PermissionRequest"));
        Assert.Null(AntigravityHookReducer.Reduce(JsonSerializer.SerializeToElement(new {
            hookEventName = "SessionStart", conversationId = "../../bad" })));
    }

    [Fact]
    public void ProvidersWithSameIdStaySeparateAndCodexReceiptDoesNotHideAntigravity()
    {
        var now = DateTimeOffset.UtcNow;
        var codex = new AgentStatusSnapshot { SessionId = Id, State = AgentDisplayState.Done, UpdatedAt = now };
        var ag = Event("Stop", fullyIdle: true)!;
        var selection = new SessionSelection();
        Assert.Equal(2, selection.Candidates([codex, ag], "unused").Count);
        var receipts = new Dictionary<string, ReadReceipt?> { [codex.ConversationKey] = new("read", false) };
        var selected = selection.Select([codex, ag], new(), new Dictionary<string,string[]>(), now, receipts);
        Assert.Single(selected);
        Assert.Equal("antigravity", selected[0].Provider);
    }

    [Fact]
    public void QuestionsSurviveCompletedLimitAndSnapshotCloneIsIndependent()
    {
        var row = Event("PreToolUse", tool: new { id = "q", name = "ask_question", args = new {
            questions = new[] { new { question = "请确认" } } } })!;
        var clone = row.Clone();
        clone.PendingQuestions[0] = "changed";
        Assert.Equal("请确认", row.PendingQuestions[0]);
        Assert.Empty(Event("Stop", row, fullyIdle: true)!.PendingQuestions);
        var failed = Event("Stop", row, error: "failed")!;
        Assert.Equal(AgentDisplayState.Failed, failed.State);
        Assert.Empty(failed.PendingQuestions);
    }

    [Fact]
    public void InstallerPreservesOtherHooksAndIsIdempotent()
    {
        using var temp = new TempDirectory();
        var path = Path.Combine(temp.Path, "hooks.json");
        var exe = Path.Combine(temp.Path, "some folder", "CodexStatus.Hook.exe");
        Directory.CreateDirectory(Path.GetDirectoryName(exe)!);
        File.WriteAllText(exe, "fixture");
        File.WriteAllText(path, "{\"other-hook\":{\"enabled\":false},\"custom-field\":42}");
        Assert.True(AntigravityHookInstaller.Install(path, exe));
        Assert.False(AntigravityHookInstaller.Install(path, exe));
        var root = JsonNode.Parse(File.ReadAllText(path))!;
        Assert.Equal(42, root["custom-field"]!.GetValue<int>());
        Assert.False(root["other-hook"]!["enabled"]!.GetValue<bool>());
        Assert.Single(Directory.GetFiles(temp.Path, "*.beacon-backup-*"));
        var hook = root[AntigravityHookInstaller.HookName]!;
        Assert.Equal("*", hook["PreToolUse"]![0]!["matcher"]!.GetValue<string>());
        Assert.EndsWith("\" --antigravity", hook["SessionStart"]![0]!["command"]!.GetValue<string>());
        Assert.DoesNotContain("auto_approve", root.ToJsonString());
    }

    [Fact]
    public void InvalidConfigIsNotOverwritten()
    {
        using var temp = new TempDirectory();
        var path = Path.Combine(temp.Path, "hooks.json");
        var exe = Path.Combine(temp.Path, "hook.exe");
        File.WriteAllText(exe, "fixture");
        File.WriteAllText(path, "invalid-json");
        Assert.ThrowsAny<JsonException>(() => AntigravityHookInstaller.Install(path, exe));
        Assert.Equal("invalid-json", File.ReadAllText(path));
    }
}
