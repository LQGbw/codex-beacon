using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Media;
using System.Windows;
using System.Windows.Threading;
using CodexStatus.Core;
using Forms = System.Windows.Forms;

namespace CodexStatus.Tray;

internal sealed class TrayApplicationController : IDisposable
{
    private readonly Dispatcher _dispatcher = Dispatcher.CurrentDispatcher;
    private CodexStatusSettings _settings = SettingsStore.Load();
    private Forms.NotifyIcon? _notifyIcon;
    private Forms.ToolStripMenuItem? _showPillMenuItem;
    private FileSystemWatcher? _watcher;
    private DispatcherTimer? _pollTimer;
    private DispatcherTimer? _elapsedTimer;
    private FloatingPillWindow? _pillWindow;
    private readonly AntigravityLiveClient _antigravity = new();
    private List<AgentStatusSnapshot> _antigravityLive = [];
    private bool _readingAntigravity;
    private DateTime _nextAntigravity;
    private async void RefreshAntigravity()
    {
        if (_disposed || _readingAntigravity || DateTime.UtcNow < _nextAntigravity) return;
        _readingAntigravity = true;
        try { _antigravityLive = await _antigravity.ReadAsync(); }
        catch (Exception) { _antigravityLive = []; }
        finally { _readingAntigravity = false; _nextAntigravity = DateTime.UtcNow.AddSeconds(3); }
    }
    private readonly QuestionIndex _questionIndex = new();
    private Dictionary<string, string[]> _questions = new();
    private Dictionary<string, string[]> AllQuestions
    {
        get
        {
            var questions = new Dictionary<string, string[]>(_questions);
            foreach (var row in _rawStatus.Sessions.Where(s => s.Provider == "antigravity" && s.PendingQuestions.Length > 0))
                questions[row.ConversationKey] = row.PendingQuestions;
            return questions;
        }
    }
    private Dictionary<string, string[]> VisibleQuestions
    {
        get
        {
            var questions = AllQuestions;
            return _effectiveStatus.Sessions.Where(s => s.State != AgentDisplayState.Stale && questions.ContainsKey(s.ConversationKey))
                .ToDictionary(s => s.ConversationKey, s => questions[s.ConversationKey]);
        }
    }
    private readonly SessionTitles _titles = new();
    private readonly SessionSelection _selection = new();
    private readonly Dictionary<string, ReadReceipt?> _receipts = new(StringComparer.OrdinalIgnoreCase);
    private readonly SemaphoreSlim _readGate = new(1);
    private readonly CancellationTokenSource _readLifetime = new();
    private CodexReadStateClient? _readClient;
    private Task _readLoop = Task.CompletedTask;
    private string? _readHome;
    private bool _disposed;

    private async Task MonitorReadStates()
    {
        while (!_disposed)
        {
            await _readGate.WaitAsync();
            try
            {
                if (_disposed) return;
                if (_readHome != _settings.CodexHomePath)
                {
                    if (_readClient is not null) await _readClient.DisposeAsync();
                    _readClient = null;
                    _receipts.Clear();
                    _readHome = _settings.CodexHomePath;
                }
                var candidates = _selection.Candidates(_rawStatus.Sessions, _readHome).Where(s => s.Provider == "codex").ToList();
                if (candidates.Count > 0)
                {
                    _readClient ??= await CodexReadStateClient.ConnectAsync(_readHome, cancellationToken: _readLifetime.Token);
                    foreach (var session in candidates)
                    {
                        if (_disposed) return;
                        try { _receipts[session.ConversationKey] = await _readClient.ReadAsync(session.SessionId); }
                        catch (ReadStateRequestException) { _receipts[session.ConversationKey] = null; }
                    }
                }
            }
            catch (Exception error)
            {
                try { File.WriteAllText(Path.Combine(_settings.StateDirectory, "read-sync-error.log"),
                    $"{DateTimeOffset.Now:O}\n{error}"); } catch (Exception) { }
                _receipts.Clear();
                if (_readClient is not null)
                {
                    try { await _readClient.DisposeAsync(); } catch (Exception) { }
                    _readClient = null;
                }
            }
            finally
            {
                if (_disposed) _readClient?.Stop();
                _readGate.Release();
            }
            if (_disposed) return;
            _effectiveStatus = BuildEffectiveStatus(_rawStatus);
            UpdateUi();
            try { await Task.Delay(TimeSpan.FromSeconds(3), _readLifetime.Token); }
            catch (OperationCanceledException) { return; }
        }
    }

    private async Task<ReadReceipt> MarkReadAsync(string id, string revision)
    {
        await _readGate.WaitAsync();
        try
        {
            if (_disposed || _readClient is null) throw new IOException("已读接口暂不可用，请稍后重试。");
            var receipt = await _readClient.MarkReadAsync(id, revision);
            _receipts["codex:" + id] = receipt;
            _effectiveStatus = BuildEffectiveStatus(_rawStatus);
            UpdateUi();
            return receipt;
        }
        finally { _readGate.Release(); }
    }
    private bool _readingQuestions;
    private DateTime _nextRead;
    private async void RefreshQuestions()
    {
        if (_readingQuestions || DateTime.UtcNow < _nextRead) return;
        _readingQuestions = true;
        var sessions = _rawStatus.Sessions;
        var home = _settings.CodexHomePath;
        try { _questions = await Task.Run(() => _questionIndex.Read(sessions, home)); }
        finally { _readingQuestions = false; _nextRead = DateTime.UtcNow.AddSeconds(2); }
    }

    private SessionsFlyoutWindow? _flyoutWindow;
    private SettingsWindow? _settingsWindow;
    private AggregatedStatus _rawStatus = CreateIdleStatus();
    private AggregatedStatus _effectiveStatus = CreateIdleStatus();
    private (AgentDisplayState, string, string)? _iconKey;
    private Icon? _currentIcon;
    private AgentDisplayState? _previousPrimaryState;
    private bool _previousWaiting;
    private bool _hasRenderedStatus;

    public void Start()
    {
        Directory.CreateDirectory(_settings.StateDirectory);
        ConfigureNotifyIcon();
        ConfigureWatcher();
        ConfigureTimers();
        LoadState();

        _readLoop = MonitorReadStates();

        if (_settings.ShowFloatingPill)
        {
            ShowPill();
        }
    }

    public void ApplySettings(CodexStatusSettings settings)
    {
        _settings = settings;
        Directory.CreateDirectory(_settings.StateDirectory);
        ConfigureWatcher();

        if (_settings.ShowFloatingPill)
        {
            ShowPill();
        }
        else
        {
            HidePill();
        }

        if (_pillWindow is not null)
        {
            _pillWindow.Topmost = _settings.AlwaysOnTop;
            _pillWindow.UpdateStatus(_effectiveStatus, _settings, VisibleQuestions.Values.Sum(items => items.Length), _titles);
        }

        TrySetStartup();
        LoadState();
    }

    public void ReinstallHooks()
    {
        var hookPath = FindHookExecutable();
        if (hookPath is null)
        {
            System.Windows.MessageBox.Show(
                "CodexStatus.Hook.exe was not found. Build or publish CodexStatus.Hook, then try again.",
                "Codex Status",
                MessageBoxButton.OK,
                MessageBoxImage.Warning);
            return;
        }

        try
        {
            var result = CodexHookInstaller.Install(_settings.CodexHomePath, hookPath, reviewExecutable: Environment.ProcessPath);
            System.Windows.MessageBox.Show(
                $"Codex hooks updated.\n\nPath: {result.HooksPath}\nHandlers added: {result.AddedHandlerCount}\n\nCodex may require hook trust review before hooks run.",
                "Codex Status",
                MessageBoxButton.OK,
                MessageBoxImage.Information);
        }
        catch (Exception exception)
        {
            System.Windows.MessageBox.Show(
                $"Unable to install Codex hooks.\n\n{exception.Message}",
                "Codex Status",
                MessageBoxButton.OK,
                MessageBoxImage.Error);
        }
    }

    public void OpenStateFolder() => OpenFolder(_settings.StateDirectory);

    private void ConfigureNotifyIcon()
    {
        _notifyIcon?.Dispose();
        _showPillMenuItem = new Forms.ToolStripMenuItem("显示悬浮条")
        {
            Checked = _settings.ShowFloatingPill
        };
        _showPillMenuItem.Click += (_, _) => TogglePill();

        var menu = new Forms.ContextMenuStrip();
        menu.Opening += (_, _) =>
        {
            if (_showPillMenuItem is not null)
            {
                _showPillMenuItem.Checked = _settings.ShowFloatingPill;
                _showPillMenuItem.Text = _settings.ShowFloatingPill ? "隐藏悬浮条" : "显示悬浮条";
            }
        };
        menu.Items.Add(_showPillMenuItem);
        menu.Items.Add("Open status folder", null, (_, _) => OpenFolder(_settings.StateDirectory));
        menu.Items.Add("Open Codex home folder", null, (_, _) => OpenFolder(_settings.CodexHomePath));
        menu.Items.Add("Reinstall Codex hooks", null, (_, _) => _dispatcher.Invoke(ReinstallHooks));
        menu.Items.Add("设置", null, (_, _) => _dispatcher.Invoke(ShowSettings));
        menu.Items.Add(new Forms.ToolStripSeparator());
        menu.Items.Add("退出", null, (_, _) => _dispatcher.Invoke(() => System.Windows.Application.Current.Shutdown()));

        _notifyIcon = new Forms.NotifyIcon
        {
            ContextMenuStrip = menu,
            Visible = true,
            Text = "Codex Status"
        };
        _notifyIcon.DoubleClick += (_, _) => _dispatcher.Invoke(ShowFlyout);
    }

    private void ConfigureWatcher()
    {
        _watcher?.Dispose();
        Directory.CreateDirectory(_settings.StateDirectory);

        _watcher = new FileSystemWatcher(_settings.StateDirectory, StateFileNames.AggregatedStateFileName)
        {
            NotifyFilter = NotifyFilters.FileName | NotifyFilters.LastWrite | NotifyFilters.Size,
            EnableRaisingEvents = true
        };

        _watcher.Created += OnStateFileChanged;
        _watcher.Changed += OnStateFileChanged;
        _watcher.Renamed += OnStateFileChanged;
    }

    private void ConfigureTimers()
    {
        _pollTimer = new DispatcherTimer(DispatcherPriority.Background)
        {
            Interval = TimeSpan.FromMilliseconds(500)
        };
        _pollTimer.Tick += (_, _) => LoadState();
        _pollTimer.Start();

        _elapsedTimer = new DispatcherTimer(DispatcherPriority.Background)
        {
            Interval = TimeSpan.FromSeconds(1)
        };
        _elapsedTimer.Tick += (_, _) => UpdateUi();
        _elapsedTimer.Start();
    }

    private void OnStateFileChanged(object sender, FileSystemEventArgs e) =>
        _dispatcher.BeginInvoke(LoadState);

    private void LoadState()
    {
        try
        {
            _rawStatus = AtomicJsonFile.Read<AggregatedStatus>(StateFileNames.GetStatePath(_settings.StateDirectory))
                ?? CreateIdleStatus();
        }
        catch
        {
            return;
        }

        // Provider files live in separate stores; IDs can safely overlap.
        _rawStatus.Sessions.AddRange(StatusAggregator.Aggregate(Path.Combine(_settings.StateDirectory, "antigravity"))
            .Sessions.Where(s => s.Provider == "antigravity"));
        foreach (var live in _antigravityLive)
        {
            var hook = _rawStatus.Sessions.FirstOrDefault(s => s.ConversationKey == live.ConversationKey);
            _rawStatus.Sessions.RemoveAll(s => s.ConversationKey == live.ConversationKey);
            _rawStatus.Sessions.Add(AntigravitySessionMerge.Merge(live, hook));
        }
        RefreshAntigravity();
        _effectiveStatus = BuildEffectiveStatus(_rawStatus);
        _titles.Refresh(_settings.CodexHomePath);
        RefreshQuestions();
        UpdateUi();
    }

    private AggregatedStatus BuildEffectiveStatus(AggregatedStatus status)
    {
        var now = DateTimeOffset.UtcNow;
        var sessions = _selection.Select(status.Sessions, _settings, AllQuestions, now, _receipts);
        var copy = new AggregatedStatus
        {
            SchemaVersion = status.SchemaVersion,
            UpdatedAt = status.UpdatedAt,
            Sessions = sessions,
            ActiveCount = sessions.Count(StatusAggregator.IsActive),
            WaitingApprovalCount = sessions.Count(s => s.WaitingOnApproval || s.State == AgentDisplayState.WaitingForApproval),
            FailedCount = sessions.Count(s => s.State == AgentDisplayState.Failed),
            Primary = sessions.FirstOrDefault()?.Clone()
        };

        if (copy.Primary is null)
        {
            copy.Primary = CreateIdleSnapshot(now);
            return copy;
        }

        copy.Primary.State = SessionDisplay.State(copy.Primary, _settings);
        copy.Primary.Label = SessionDisplay.Name(copy.Primary.State);
        return copy;
    }

    private void UpdateUi()
    {
        var primary = _effectiveStatus.Primary ?? CreateIdleSnapshot(DateTimeOffset.UtcNow);
        PlayTransitionSounds(primary);

        if (_notifyIcon is not null)
        {
            var key = (primary.State, _settings.TrayLogo, _settings.TrayColor);
            if (_iconKey != key || _notifyIcon.Icon is null)
            {
                var oldIcon = _currentIcon;
                _currentIcon = IconFactory.Create(primary.State, _settings.TrayLogo, _settings.TrayColor);
                _notifyIcon.Icon = _currentIcon;
                _iconKey = key;
                oldIcon?.Dispose();
            }
            _notifyIcon.Text = TruncateForTooltip("会话灯 · " + BuildTooltip(_effectiveStatus));
        }

        _pillWindow?.UpdateStatus(_effectiveStatus, _settings, VisibleQuestions.Values.Sum(items => items.Length), _titles);
        _flyoutWindow?.UpdateSessions(_effectiveStatus, VisibleQuestions, _titles, _receipts);
    }

    private void PlayTransitionSounds(AgentStatusSnapshot primary)
    {
        var waiting = primary.State == AgentDisplayState.WaitingForApproval || primary.WaitingOnApproval;
        if (_hasRenderedStatus)
        {
            if (_settings.PlaySoundOnApproval && !_previousWaiting && waiting)
            {
                SystemSounds.Exclamation.Play();
            }

            if (_settings.PlaySoundOnDone
                && _previousPrimaryState is not null
                && IsActiveState(_previousPrimaryState.Value)
                && primary.State == AgentDisplayState.Done)
            {
                SystemSounds.Asterisk.Play();
            }
        }

        _previousWaiting = waiting;
        _previousPrimaryState = primary.State;
        _hasRenderedStatus = true;
    }

    private void ShowPill()
    {
        if (_pillWindow is null)
        {
            _pillWindow = new FloatingPillWindow(_settings)
            {
                Topmost = _settings.AlwaysOnTop
            };
            _pillWindow.HideRequested += (_, _) => TogglePill();
            _pillWindow.FlyoutRequested += (_, _) => ShowFlyout();
            _pillWindow.Closed += (_, _) => _pillWindow = null;
        }

        _pillWindow.UpdateStatus(_effectiveStatus, _settings, VisibleQuestions.Values.Sum(items => items.Length), _titles);
        _pillWindow.Show();
        _pillWindow.PositionIfNeeded();
    }

    private void HidePill() => _pillWindow?.Hide();

    private void TogglePill()
    {
        _settings.ShowFloatingPill = !_settings.ShowFloatingPill;
        SettingsStore.Save(_settings);
        if (_settings.ShowFloatingPill)
        {
            ShowPill();
        }
        else
        {
            HidePill();
        }
    }

    private void ShowFlyout()
    {
        _flyoutWindow?.Close();
        _flyoutWindow = new SessionsFlyoutWindow(_effectiveStatus, _settings, VisibleQuestions, _titles, _receipts, MarkReadAsync);
        _flyoutWindow.Closed += (_, _) => _flyoutWindow = null;
        _flyoutWindow.Show();

        if (_pillWindow is not null && _pillWindow.IsVisible)
        {
            _flyoutWindow.UpdateLayout();
            var workArea = SystemParameters.WorkArea;
            var width = _flyoutWindow.ActualWidth > 0 ? _flyoutWindow.ActualWidth : 360;
            var height = _flyoutWindow.ActualHeight > 0 ? _flyoutWindow.ActualHeight : 260;
            _flyoutWindow.Left = Math.Min(Math.Max(workArea.Left, _pillWindow.Left + _pillWindow.ActualWidth - width), workArea.Right - width);
            _flyoutWindow.Top = Math.Min(Math.Max(workArea.Top, _pillWindow.Top - 12 - height), workArea.Bottom - height);
        }

        _flyoutWindow.Activate();
    }

    private void ShowSettings()
    {
        if (_settingsWindow is { IsVisible: true })
        {
            _settingsWindow.Activate();
            return;
        }

        _settingsWindow = new SettingsWindow(_settings, this);
        _settingsWindow.Closed += (_, _) => _settingsWindow = null;
        _settingsWindow.Show();
    }

    private void TrySetStartup()
    {
        try
        {
            var executablePath = Environment.ProcessPath;
            if (!string.IsNullOrWhiteSpace(executablePath))
            {
                StartupRegistry.SetEnabled(_settings.StartWithWindows, executablePath);
            }
        }
        catch
        {
            System.Windows.MessageBox.Show(
                "Start with Windows could not be updated. The rest of your settings were saved.",
                "Codex Status",
                MessageBoxButton.OK,
                MessageBoxImage.Warning);
        }
    }

    private static void OpenFolder(string path)
    {
        Directory.CreateDirectory(path);
        Process.Start(new ProcessStartInfo
        {
            FileName = path,
            UseShellExecute = true
        });
    }

    private static string? FindHookExecutable()
    {
        var baseDirectory = AppContext.BaseDirectory;
        var configuration = GetBuildConfiguration(baseDirectory);
        var candidates = new[]
        {
            Path.Combine(baseDirectory, "CodexStatus.Hook.exe"),
            Path.Combine(baseDirectory, "hook", "CodexStatus.Hook.exe"),
            Path.GetFullPath(Path.Combine(baseDirectory, "..", "..", "..", "..", "CodexStatus.Hook", "bin", configuration, "net10.0", "CodexStatus.Hook.exe")),
            Path.GetFullPath(Path.Combine(baseDirectory.Replace("CodexStatus.Tray", "CodexStatus.Hook"), "CodexStatus.Hook.exe"))
        };

        return candidates.FirstOrDefault(File.Exists);
    }

    private static string GetBuildConfiguration(string baseDirectory) =>
        baseDirectory.Contains($"{Path.DirectorySeparatorChar}Release{Path.DirectorySeparatorChar}", StringComparison.OrdinalIgnoreCase)
            ? "Release"
            : "Debug";

    private static AggregatedStatus CreateIdleStatus()
    {
        var now = DateTimeOffset.UtcNow;
        return new AggregatedStatus
        {
            UpdatedAt = now,
            Primary = CreateIdleSnapshot(now)
        };
    }

    private static AgentStatusSnapshot CreateIdleSnapshot(DateTimeOffset now) => new()
    {
        State = AgentDisplayState.Idle,
        Label = "Codex: Idle",
        StartedAt = now,
        UpdatedAt = now
    };

    private static string BuildTooltip(AggregatedStatus status)
    {
        var primary = status.Primary ?? CreateIdleSnapshot(DateTimeOffset.UtcNow);
        var lines = new List<string> { primary.Label };
        var location = primary.RepoName ?? primary.Cwd;
        if (!string.IsNullOrWhiteSpace(location))
        {
            lines.Add(location);
        }

        if (primary.Backend != "live-api") lines.Add(FormatElapsed(primary, showPrefix: true));
        if (status.Sessions.Count > 1)
        {
            lines.Add($"{status.ActiveCount} active, {status.WaitingApprovalCount} waiting approval");
        }

        return string.Join(Environment.NewLine, lines);
    }

    private static string FormatElapsed(AgentStatusSnapshot snapshot, bool showPrefix)
    {
        var elapsed = DateTimeOffset.UtcNow - snapshot.StartedAt;
        if (elapsed < TimeSpan.Zero)
        {
            elapsed = TimeSpan.Zero;
        }

        var formatted = elapsed.TotalHours >= 1
            ? $"{(int)elapsed.TotalHours:00}:{elapsed.Minutes:00}:{elapsed.Seconds:00}"
            : $"{elapsed.Minutes:00}:{elapsed.Seconds:00}";
        return showPrefix ? $"Elapsed {formatted}" : formatted;
    }

    private static string TruncateForTooltip(string value) =>
        value.Length <= 63 ? value : value[..60] + "...";

    private static bool IsActiveState(AgentDisplayState state) =>
        state is not AgentDisplayState.Idle
            and not AgentDisplayState.Done
            and not AgentDisplayState.Failed
            and not AgentDisplayState.Stale
            and not AgentDisplayState.Unknown;

    public void Dispose()
    {
        _disposed = true;
        _readLifetime.Cancel();
        // Shutdown cannot await a dispatcher continuation. Stop only our owned protocol process.
        _readClient?.Stop();
        _pollTimer?.Stop();
        _elapsedTimer?.Stop();
        _watcher?.Dispose();
        _pillWindow?.Close();
        _flyoutWindow?.Close();
        _settingsWindow?.Close();
        _notifyIcon?.Dispose();
        _currentIcon?.Dispose();
    }
}
