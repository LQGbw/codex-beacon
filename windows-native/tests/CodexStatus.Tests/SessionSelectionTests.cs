using System.Text.Json;
using CodexStatus.Core;

namespace CodexStatus.Tests;

public sealed class SessionSelectionTests
{
    [Fact]
    public void MainConversationsKeepIdentityAndExcludeExecWithSameProject()
    {
        using var temp = new TempDirectory();
        var settings = new CodexStatusSettings { CodexHomePath = temp.Path };
        var now = DateTimeOffset.UtcNow;
        AgentStatusSnapshot Row(string source)
        {
            var id = Guid.NewGuid().ToString();
            var folder = Path.Combine(temp.Path, "sessions", "2026", "12", "22");
            Directory.CreateDirectory(folder);
            var file = Path.Combine(folder, $"rollout-{id}.jsonl");
            File.WriteAllText(file, JsonSerializer.Serialize(new { type = "session_meta",
                payload = new { id, source } }) + Environment.NewLine);
            return new AgentStatusSnapshot { SessionId = id, RepoName = "SameProject",
                UpdatedAt = now, State = AgentDisplayState.Done,
                Metadata = new() { ["transcriptPath"] = file } };
        }
        var main = Row("vscode");
        var exec = Row("exec");
        var result = new SessionSelection().Select([main, main.Clone(), exec],
            settings, new Dictionary<string, string[]>(), now);
        Assert.Single(result);
        Assert.Equal(main.SessionId, result[0].SessionId);
    }

    [Fact]
    public void DefaultRetainsFiveCompletedAndExpiresOldActivityAfter24Hours()
    {
        var now = DateTimeOffset.UtcNow;
        var settings = new CodexStatusSettings();
        Assert.Equal(1440, settings.StaleAfterMinutes);
        var completed = Enumerable.Range(0, 8).Select(i => new AgentStatusSnapshot
        { SessionId = Guid.NewGuid().ToString(), State = AgentDisplayState.Done,
            UpdatedAt = now.AddMinutes(-i) }).ToList();
        var stale = new AgentStatusSnapshot { SessionId = Guid.NewGuid().ToString(),
            State = AgentDisplayState.WaitingForApproval, WaitingOnApproval = true,
            UpdatedAt = now.AddHours(-25) };
        completed.Add(stale);
        var selection = new SessionSelection();
        var questions = new Dictionary<string,string[]>();
        Assert.Equal(5, selection.Select(completed, settings, questions, now).Count);
        Assert.Equal(9, selection.Candidates(completed, settings.CodexHomePath).Count);
        Assert.True(stale.WaitingOnApproval);
    }

    [Fact]
    public void OldUnreadDoesNotReturnUntilNewActivity()
    {
        var now = DateTimeOffset.UtcNow;
        var settings = new CodexStatusSettings();
        var row = new AgentStatusSnapshot { SessionId = "main", State = AgentDisplayState.Done, UpdatedAt = now };
        var receipts = new Dictionary<string, ReadReceipt?> { [row.ConversationKey] = new("read", false) };
        var selection = new SessionSelection();
        var questions = new Dictionary<string, string[]>();
        Assert.Empty(selection.Select([row], settings, questions, now, receipts));
        Assert.Single(selection.Candidates([row], settings.CodexHomePath));
        receipts[row.ConversationKey] = new("new-message", true);
        Assert.Empty(selection.Select([row], settings, questions, now.AddDays(2), receipts));
        row.UpdatedAt = now.AddDays(2);
        Assert.Single(selection.Select([row], settings, questions, now.AddDays(2), receipts));
        receipts[row.ConversationKey] = new("read-again", false);
        Assert.Empty(selection.Select([row], settings, questions, now.AddDays(2), receipts));
    }

    [Theory]
    [InlineData(AgentDisplayState.RunningCommand, false, false)]
    [InlineData(AgentDisplayState.WaitingForApproval, true, false)]
    [InlineData(AgentDisplayState.Done, false, true)]
    public void ReadDoesNotHideWorkOrPendingActions(AgentDisplayState state, bool approval, bool question)
    {
        var now = DateTimeOffset.UtcNow;
        var row = new AgentStatusSnapshot { SessionId = "main", State = state, WaitingOnApproval = approval, UpdatedAt = now };
        var receipts = new Dictionary<string, ReadReceipt?> { [row.ConversationKey] = new("read", false) };
        var questions = new Dictionary<string, string[]>();
        if (question) questions[row.ConversationKey] = ["Choose an option"];
        var selection = new SessionSelection();
        Assert.Single(selection.Select([row], new(), questions, now, receipts));
        row.State = AgentDisplayState.Done;
        row.WaitingOnApproval = false;
        questions.Clear();
        Assert.Empty(selection.Select([row], new(), questions, now, receipts));
        row.State = AgentDisplayState.RunningCommand;
        row.UpdatedAt = now.AddSeconds(1);
        Assert.Single(selection.Select([row], new(), questions, now.AddSeconds(1), receipts));
    }

    [Fact]
    public void UnreadAndUnavailableReceiptsKeepFiveCompletionLimit()
    {
        var now = DateTimeOffset.UtcNow;
        var rows = Enumerable.Range(0, 8).Select(i => new AgentStatusSnapshot {
            SessionId = i.ToString(), State = AgentDisplayState.Done, UpdatedAt = now }).ToList();
        var receipts = rows.ToDictionary(r => r.ConversationKey, r => (ReadReceipt?)new ReadReceipt("unread", true));
        Assert.Equal(5, new SessionSelection().Select(rows, new(), new Dictionary<string, string[]>(), now, receipts).Count);
        receipts.Clear();
        Assert.Equal(5, new SessionSelection().Select(rows, new(), new Dictionary<string, string[]>(), now, receipts).Count);
    }
}
