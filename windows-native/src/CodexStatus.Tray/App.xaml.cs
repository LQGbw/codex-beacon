using System.Threading;
using System.Windows;

namespace CodexStatus.Tray;

public partial class App : System.Windows.Application
{
    private Mutex? _mutex;
    private bool _ownsMutex;
    private TrayApplicationController? _controller;

    private void OnStartup(object sender, StartupEventArgs e)
    {
        if (e.Args.SequenceEqual(new[] { "--review-permission" }))
        {
            ReviewPermission();
            return;
        }
        _mutex = new Mutex(initiallyOwned: true, @"Local\CodexStatus.Tray", out var createdNew);
        _ownsMutex = createdNew;
        if (!createdNew)
        {
            Shutdown();
            return;
        }

        ShutdownMode = ShutdownMode.OnExplicitShutdown;
        _controller = new TrayApplicationController();
        _controller.Start();
    }

    private async void ReviewPermission()
    {
        ShutdownMode = ShutdownMode.OnExplicitShutdown;
        try
        {
            var input = await Console.In.ReadToEndAsync();
            using var doc = System.Text.Json.JsonDocument.Parse(input);
            var root = doc.RootElement;
            if (root.GetProperty("hook_event_name").GetString() != "PermissionRequest" ||
                !Guid.TryParseExact(root.GetProperty("session_id").GetString(), "D", out var id)) return;
            // With the tray closed, leave approval to Codex.
            if (!Mutex.TryOpenExisting(@"Local\CodexStatus.Tray", out var trayMutex)) return;
            trayMutex.Dispose();
            var tool = root.GetProperty("tool_name").GetString();
            var cwd = root.GetProperty("cwd").GetString();
            var args = root.GetProperty("tool_input");
            var title = $"Codex 批准请求 · {id:D}";
            var window = new Window { Style = (Style)FindResource("PillWindow"), Title = title, Width = 400, SizeToContent = SizeToContent.Height, MaxHeight = 400, WindowStartupLocation = WindowStartupLocation.CenterScreen };
            var panel = new System.Windows.Controls.DockPanel();
            var heading = new System.Windows.Controls.TextBlock { Text = $"●  等待你批准　·　{tool}\n{cwd}", FontSize = 15, Foreground = System.Windows.Media.Brushes.WhiteSmoke, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0,0,0,10) };
            System.Windows.Controls.DockPanel.SetDock(heading, System.Windows.Controls.Dock.Top);
            panel.Children.Add(heading);
            var buttons = new System.Windows.Controls.StackPanel { Orientation = System.Windows.Controls.Orientation.Horizontal, HorizontalAlignment = System.Windows.HorizontalAlignment.Right };
            System.Windows.Controls.DockPanel.SetDock(buttons, System.Windows.Controls.Dock.Bottom);
            panel.Children.Add(buttons);
            var allow = new System.Windows.Controls.Button { Content = "批准本次", Style = (Style)FindResource("PillButton"), Background = new System.Windows.Media.SolidColorBrush(System.Windows.Media.Color.FromRgb(45,102,83)), Padding = new Thickness(12,5,12,5), Margin = new Thickness(4) };
            var fallback = new System.Windows.Controls.Button { Content = "\uE8A7", ToolTip = "交给 Codex 处理", Style = (Style)FindResource("IconAction"), Padding = allow.Padding, Margin = allow.Margin, IsCancel = true };
            System.Windows.Automation.AutomationProperties.SetName(fallback, "交给 Codex 处理");
            bool approved = false;
            allow.Click += (_, _) => { approved = true; window.Close(); };
            fallback.Click += (_, _) => window.Close();
            buttons.Children.Add(fallback);
            buttons.Children.Add(allow);
            panel.Children.Add(new System.Windows.Controls.TextBox { Text = System.Text.Json.JsonSerializer.Serialize(args, new System.Text.Json.JsonSerializerOptions { WriteIndented = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping }), Background = new System.Windows.Media.SolidColorBrush(System.Windows.Media.Color.FromRgb(42,44,48)), Foreground = System.Windows.Media.Brushes.WhiteSmoke, BorderThickness = new Thickness(0), Padding = new Thickness(12), MaxHeight = 220, IsReadOnly = true, TextWrapping = TextWrapping.Wrap, VerticalScrollBarVisibility = System.Windows.Controls.ScrollBarVisibility.Auto });
            heading.MouseLeftButtonDown += (_, e) => { if (e.LeftButton == System.Windows.Input.MouseButtonState.Pressed) window.DragMove(); };
            window.Content = new System.Windows.Controls.Border { Style = (Style)FindResource("PillSurface"), Child = panel };
            var timer = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromSeconds(55) };
            timer.Tick += (_, _) => window.Close();
            timer.Start();
            window.ShowDialog();
            timer.Stop();
            if (approved) Console.WriteLine("""{"hookSpecificOutput":{"hookEventName":"PermissionRequest","decision":{"behavior":"allow"}}}""");
        }
        catch (Exception) { /* Empty output delegates to Codex. */ }
        finally { Shutdown(); }
    }

    private void OnExit(object sender, ExitEventArgs e)
    {
        _controller?.Dispose();
        if (_ownsMutex)
        {
            _mutex?.ReleaseMutex();
        }

        _mutex?.Dispose();
    }
}
