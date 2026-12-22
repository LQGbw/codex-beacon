using CodexStatus.Core;

namespace CodexStatus.Tray;

internal static class SessionDisplay
{
    public static string Name(AgentDisplayState state) => state switch
    {
        AgentDisplayState.Running => "运行中",
        AgentDisplayState.Idle => "空闲",
        AgentDisplayState.SessionStarted => "会话已开始",
        AgentDisplayState.Thinking => "思考中",
        AgentDisplayState.Planning => "制定计划",
        AgentDisplayState.SpawningAgent => "启动子任务",
        AgentDisplayState.RunningAgent => "执行子任务",
        AgentDisplayState.RunningCommand => "运行命令",
        AgentDisplayState.EditingFiles => "编辑文件",
        AgentDisplayState.UsingMcpTool => "使用工具",
        AgentDisplayState.SearchingWeb => "搜索网页",
        AgentDisplayState.Compacting => "整理上下文",
        AgentDisplayState.WaitingForApproval => "等待你批准",
        AgentDisplayState.WaitingForInput => "等待你回答",
        AgentDisplayState.ProcessingResult => "处理结果",
        AgentDisplayState.Done => "已完成",
        AgentDisplayState.Failed => "失败",
        AgentDisplayState.Stale => "长时间未更新",
        _ => "状态未知"
    };

    public static AgentDisplayState State(AgentStatusSnapshot s, CodexStatusSettings settings)
    {
        if (s.WaitingOnApproval) return AgentDisplayState.WaitingForApproval;
        if (s.State is AgentDisplayState.WaitingForApproval or AgentDisplayState.Unknown || !StatusAggregator.IsActive(s)) return s.State;
        return DateTimeOffset.UtcNow - s.UpdatedAt > TimeSpan.FromMinutes(Math.Max(1, settings.StaleAfterMinutes))
            ? AgentDisplayState.Stale : s.State;
    }
}
