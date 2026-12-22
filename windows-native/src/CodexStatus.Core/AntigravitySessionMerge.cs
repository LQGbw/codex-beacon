namespace CodexStatus.Core;

public static class AntigravitySessionMerge
{
    public static AgentStatusSnapshot Merge(AgentStatusSnapshot live, AgentStatusSnapshot? hook)
    {
        if (hook is null || hook.ConversationKey != live.ConversationKey) return live.Clone();
        // A poll may have started before the latest hook arrived. Do not clear that event.
        var useHook = hook.UpdatedAt >= live.UpdatedAt
            || (live.State == AgentDisplayState.Running && hook.PendingQuestions.Length > 0);
        var result = (useHook ? hook : live).Clone();
        result.Title = live.Title ?? hook.Title;
        result.Cwd = hook.Cwd;
        result.RepoName = hook.RepoName ?? live.RepoName;
        result.Model = hook.Model;
        return result;
    }
}
