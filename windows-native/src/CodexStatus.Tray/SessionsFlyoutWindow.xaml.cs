using System.Windows;
using System.Windows.Input;
using System.Windows.Threading;
using CodexStatus.Core;

namespace CodexStatus.Tray;

public partial class SessionsFlyoutWindow : Window
{
    private bool _closeRequested;
    private readonly Func<string, string, Task<ReadReceipt>> _markRead;
    private bool _closed;
    private List<SessionRow> _rows = [];
    private readonly CodexStatusSettings _settings;

    internal SessionsFlyoutWindow(AggregatedStatus status, CodexStatusSettings settings,
        IReadOnlyDictionary<string, string[]> questions, SessionTitles titles,
        IReadOnlyDictionary<string, ReadReceipt?> receipts, Func<string, string, Task<ReadReceipt>> markRead)
    {
        _settings = settings;
        _markRead = markRead;
        InitializeComponent();
        Mode.SelectedIndex = settings.FullSessionView ? 1 : 0;
        UpdateSessions(status, questions, titles, receipts);
        Closed += (_, _) => _closed = true;
    }

    internal void UpdateSessions(AggregatedStatus status, IReadOnlyDictionary<string, string[]> questions,
        SessionTitles titles, IReadOnlyDictionary<string, ReadReceipt?> receipts)
    {
        if (_closed) return;
        var settings = _settings;
        var next = status.Sessions
            .OrderByDescending(static session => session.State == AgentDisplayState.WaitingForApproval || session.WaitingOnApproval)
            .ThenByDescending(session => questions.ContainsKey(session.ConversationKey))
            .ThenByDescending(static session => session.UpdatedAt)
            .Select(session => new SessionRow(session.SessionId, session.Provider, session.WaitingOnApproval || session.State == AgentDisplayState.WaitingForApproval,
                titles.Label(session),
                questions.TryGetValue(session.ConversationKey, out var prompts) ? $"待回答 {prompts.Length}" : SessionDisplay.Name(SessionDisplay.State(session, settings)),
                BuildMeta(session, settings),
                prompts is { Length: > 0 } ? string.Join(" · ", prompts) : Preview(session, settings),
                session.PayloadFields?.GetValueOrDefault("last_assistant_message") ?? "",
                BuildPayload(session)))
            .ToList();
        // Keep existing rows and expanded replies when only read receipts or elapsed time change.
        static object Key(SessionRow row) => (row.ConversationKey, row.Waiting, row.Label,
            row.State, row.Detail, row.Reply, row.Payload);
        if (!_rows.Select(Key).SequenceEqual(next.Select(Key)))
        {
            _rows = next;
            SessionsList.ItemsSource = _rows;
        }
        foreach (var row in _rows) row.SetReceipt(receipts.GetValueOrDefault(row.ConversationKey));
    }

    private void OnPreviewKeyDown(object sender, System.Windows.Input.KeyEventArgs e)
    {
        if (e.Key == Key.Escape)
        {
            RequestClose();
        }
    }

    private void OnDeactivated(object? sender, EventArgs e) => RequestClose();

    private void RequestClose()
    {
        if (_closeRequested)
        {
            return;
        }

        _closeRequested = true;
        Deactivated -= OnDeactivated;
        Dispatcher.BeginInvoke(() =>
        {
            if (IsVisible)
            {
                Close();
            }
        }, DispatcherPriority.Background);
    }

    private static string BuildMeta(AgentStatusSnapshot session, CodexStatusSettings settings)
    {
        var parts = new List<string>();
        parts.Add($"更新于 {session.UpdatedAt.ToLocalTime():MM-dd HH:mm}");
        if (settings.ShowElapsedTime && session.Backend != "live-api")
        {
            parts.Add("本轮耗时 " + FormatElapsed(session));
        }

        if (!string.IsNullOrWhiteSpace(session.Model))
        {
            parts.Add(session.Model);
        }

        return string.Join(" | ", parts);
    }

    private static string FormatElapsed(AgentStatusSnapshot snapshot)
    {
        var elapsed = (snapshot.CompletedAt ?? (snapshot.State is AgentDisplayState.Done or AgentDisplayState.Failed ? snapshot.UpdatedAt : DateTimeOffset.UtcNow)) - snapshot.StartedAt;
        if (elapsed < TimeSpan.Zero)
        {
            elapsed = TimeSpan.Zero;
        }

        return elapsed.TotalHours >= 1
            ? $"{(int)elapsed.TotalHours:00}:{elapsed.Minutes:00}:{elapsed.Seconds:00}"
            : $"{elapsed.Minutes:00}:{elapsed.Seconds:00}";
    }

    private static string BuildPayload(AgentStatusSnapshot session)
    {
        if (session.PayloadFields is null || session.PayloadFields.Count == 0)
        {
            return string.Empty;
        }

        return string.Join(
            Environment.NewLine,
            session.PayloadFields.Select(static field => $"{field.Key}: {field.Value}"));
    }

    private static string Preview(AgentStatusSnapshot session, CodexStatusSettings settings)
    {
        var text = session.Error ?? session.ApprovalReason ?? session.PayloadFields?.GetValueOrDefault("last_assistant_message")
            ?? session.PayloadFields?.GetValueOrDefault("prompt") ?? session.Detail ?? "";
        if (settings.HideCommandText && session.State == AgentDisplayState.RunningCommand) return "正在执行命令";
        return text.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries).FirstOrDefault()?.Trim().Replace("**", "") ?? "";
    }

    private async void MarkRead(object sender, RoutedEventArgs e)
    {
        if (sender is not FrameworkElement { DataContext: SessionRow row }
            || !row.CanMarkRead || row.Receipt is null) return;
        var revision = row.Receipt.Revision;
        row.SetBusy(true);
        try
        {
            if (_closed) return;
            row.SetReceipt(await _markRead(row.SessionId, revision));
        }
        catch (Exception error)
        {
            row.SetReceipt(null, "同步未完成，请等待刷新后再次点击");
            if (!_closed) System.Windows.MessageBox.Show(
                "已读状态未同步。对话可能有新消息，请查看最新内容后再次点击。" + Environment.NewLine + error.Message, "标为已读");
        }
        finally { row.SetBusy(false); }
    }

    public sealed record SessionRow(string SessionId, string Provider, bool Waiting, string Label, string State, string Meta,
        string Detail, string Reply, string Payload) : System.ComponentModel.INotifyPropertyChanged
    {
        public string ConversationKey => Provider + ":" + SessionId;
        public string ProviderMark => Provider == "antigravity" ? "A" : "C";
        public string ProviderName => Provider == "antigravity" ? "Antigravity" : "Codex";
        public string OpenTooltip => Provider == "antigravity" ? "请在 Antigravity 中查看此对话，精准跳转尚未接入" : "打开对话";
        public Visibility ReadActionVisibility => Provider == "codex" ? Visibility.Visible : Visibility.Collapsed;
        public bool CanOpen => Provider == "codex" && Guid.TryParseExact(SessionId, "D", out _);
        public ReadReceipt? Receipt { get; private set; }
        private bool _busy;
        public bool IsUnread => Provider == "codex" && Receipt?.Unread == true;
        public bool CanMarkRead => IsUnread && !_busy;
        public void SetBusy(bool busy)
        {
            _busy = busy;
            PropertyChanged?.Invoke(this, new(nameof(CanMarkRead)));
        }
        public string ReadTooltip { get; private set; } = "正在读取 Codex 已读状态";
        public event System.ComponentModel.PropertyChangedEventHandler? PropertyChanged;
        public void SetReceipt(ReadReceipt? receipt, string? message = null)
        {
            Receipt = receipt;
            ReadTooltip = message ?? (receipt is null ? "此对话暂不支持已读同步" :
                receipt.Unread ? "标为已读" : "已读");
            PropertyChanged?.Invoke(this, new(nameof(CanMarkRead)));
            PropertyChanged?.Invoke(this, new(nameof(IsUnread)));
            PropertyChanged?.Invoke(this, new(nameof(ReadTooltip)));
        }
    }
    private void ChangeMode(object sender, System.Windows.Controls.SelectionChangedEventArgs e)
    {
        bool full = Mode.SelectedIndex == 1;
        var area = SystemParameters.WorkArea;
        double right = Left + Width;
        Width = Math.Min(full ? 400 : 264, area.Width);
        MaxHeight = Math.Min(full ? 460 : 260, area.Height);
        if (IsVisible)
        {
            UpdateLayout();
            Left = Math.Clamp(right - Width, area.Left, area.Right - Width);
            Top = Math.Clamp(Top, area.Top, Math.Max(area.Top, area.Bottom - ActualHeight));
        }
        if (full == _settings.FullSessionView) return;
        _settings.FullSessionView = full;
        SettingsStore.Save(_settings);
    }

    private void ShowApproval(object sender, RoutedEventArgs e)
    {
        if (sender is not FrameworkElement { DataContext: SessionRow row } || !row.CanOpen) return;
        // Multiple simultaneous requests each have their own review window.
        foreach (var process in System.Diagnostics.Process.GetProcessesByName("CodexStatus.Tray"))
        {
            using (process)
            {
                if (process.MainWindowTitle != $"Codex 批准请求 · {row.SessionId}") continue;
                var handle = process.MainWindowHandle;
                ShowWindowAsync(handle, 9);
                if (SetForegroundWindow(handle)) return;
            }
        }
        OpenThread(sender, e);
    }

    [System.Runtime.InteropServices.DllImport("user32.dll")]
    private static extern bool SetForegroundWindow(IntPtr handle);
    [System.Runtime.InteropServices.DllImport("user32.dll")]
    private static extern bool ShowWindowAsync(IntPtr handle, int command);

    private void OpenThread(object sender, RoutedEventArgs e)
    {
        if (sender is not FrameworkElement { DataContext: SessionRow row } || !row.CanOpen) return;
        try
        {
            System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(
                $"codex://threads/{row.SessionId}") { UseShellExecute = true });
        }
        catch (System.ComponentModel.Win32Exception error)
        {
            System.Windows.MessageBox.Show($"无法打开 Codex 对话。\n{error.Message}", "打开对话");
        }
    }
}
