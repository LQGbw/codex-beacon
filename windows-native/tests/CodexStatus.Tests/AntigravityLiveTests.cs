using System.Text.Json;
using CodexStatus.Core;

namespace CodexStatus.Tests;

public sealed class AntigravityLiveTests
{
    private static AgentStatusSnapshot? Parse(string runState = "RUN_STATE_RUNNING", bool archived = false,
        string? parent = null, string? title = "真实对话标题", string? updated = "2026-12-22T11:42:45Z") =>
        AntigravityLiveClient.Parse(JsonSerializer.SerializeToElement(new {
            id = "11111111-1111-4111-8111-111111111111",
            metadata = new { parentConversationId = parent },
            annotations = new { title, archived },
            state = new { summary = "摘要标题", runState, updateTime = updated }
        }));

    [Theory]
    [InlineData("RUN_STATE_RUNNING", AgentDisplayState.Running)]
    [InlineData("RUN_STATE_CANCELLING", AgentDisplayState.Running)]
    [InlineData("RUN_STATE_IDLE", AgentDisplayState.Idle)]
    public void ParsesRealTitleAndRunState(string state, AgentDisplayState expected)
    {
        var row = Parse(state)!;
        Assert.Equal(expected, row.State);
        Assert.Equal("真实对话标题", row.Title);
        Assert.Equal("antigravity", row.Provider);
        Assert.Equal("live-api", row.Backend);
        Assert.False(row.WaitingOnApproval);
        Assert.Empty(row.PendingQuestions);
    }

    [Fact]
    public void FiltersArchivedChildrenInvalidTimeAndUnknownState()
    {
        Assert.Null(Parse(archived: true));
        Assert.Null(Parse(parent: "parent"));
        Assert.Null(Parse(updated: "invalid"));
        Assert.Null(Parse("RUN_STATE_UNSPECIFIED"));
        Assert.Equal("摘要标题", Parse(title: null)!.Title);
    }

    [Fact]
    public void IdlePollCannotDismissANewerQuestionHook()
    {
        var live = Parse("RUN_STATE_IDLE")!;
        var hook = live.Clone();
        hook.Backend = "hooks";
        hook.UpdatedAt = live.UpdatedAt.AddSeconds(1);
        hook.State = AgentDisplayState.WaitingForInput;
        hook.PendingQuestions = ["请确认"];
        hook.RepoName = "真实项目";
        var result = AntigravitySessionMerge.Merge(live, hook);
        Assert.Equal(AgentDisplayState.WaitingForInput, result.State);
        Assert.Single(result.PendingQuestions);
        Assert.Equal("真实项目", result.RepoName);
        result.PendingQuestions[0] = "changed";
        Assert.Equal("请确认", hook.PendingQuestions[0]);
    }

    [Fact]
    public void RunningPollKeepsQuestionButLaterIdleClearsIt()
    {
        var live = Parse()!;
        var hook = live.Clone();
        hook.UpdatedAt = live.UpdatedAt.AddSeconds(-1);
        hook.PendingQuestions = ["请确认"];
        hook.State = AgentDisplayState.WaitingForInput;
        Assert.Single(AntigravitySessionMerge.Merge(live, hook).PendingQuestions);
        live.State = AgentDisplayState.Idle;
        var result = AntigravitySessionMerge.Merge(live, hook);
        Assert.Empty(result.PendingQuestions);
        Assert.Equal(AgentDisplayState.Idle, result.State);
    }

    [Fact]
    public void IdleListRemainsBoundedAndOldChatsStayHidden()
    {
        var now = DateTimeOffset.UtcNow;
        var rows = Enumerable.Range(0, 10).Select(i => {
            var row = Parse("RUN_STATE_IDLE")!;
            row.SessionId = Guid.NewGuid().ToString();
            row.UpdatedAt = now.AddMinutes(-i);
            return row;
        }).ToList();
        var old = Parse()!;
        old.UpdatedAt = now.AddHours(-25);
        rows.Add(old);
        var selection = new SessionSelection();
        var result = selection.Select(rows, new CodexStatusSettings { StaleAfterMinutes = 1440 },
            new Dictionary<string, string[]>(), now);
        Assert.Equal(5, result.Count);
        Assert.DoesNotContain(result, s => s.SessionId == old.SessionId);
    }
}
