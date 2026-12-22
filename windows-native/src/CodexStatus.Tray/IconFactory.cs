using System.Drawing;
using System.Runtime.InteropServices;
using CodexStatus.Core;

namespace CodexStatus.Tray;

internal static class IconFactory
{
    public static Icon Create(AgentDisplayState state, string logo, string theme)
    {
        var color = state switch
        {
            AgentDisplayState.WaitingForApproval => Color.FromArgb(245, 158, 11),
            AgentDisplayState.Done => Color.FromArgb(34, 197, 94),
            AgentDisplayState.Failed => Color.FromArgb(239, 68, 68),
            AgentDisplayState.Stale => Color.FromArgb(148, 163, 184),
            AgentDisplayState.Idle or AgentDisplayState.Unknown => Color.FromArgb(156, 163, 175),
            _ => Color.FromArgb(59, 130, 246)
        };

        var accent = theme switch
        {
            "teal" => Color.FromArgb(0, 123, 119),
            "coral" => Color.FromArgb(193, 69, 60),
            _ => Color.FromArgb(88, 74, 197)
        };
        using var bitmap = new Bitmap(32, 32);
        using (var graphics = Graphics.FromImage(bitmap))
        {
            graphics.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
            using var field = new System.Drawing.Drawing2D.GraphicsPath();
            field.AddArc(1, 1, 10, 10, 180, 90);
            field.AddArc(21, 1, 10, 10, 270, 90);
            field.AddArc(21, 21, 10, 10, 0, 90);
            field.AddArc(1, 21, 10, 10, 90, 90);
            field.CloseFigure();
            using var fill = new SolidBrush(accent);
            graphics.FillPath(fill, field);
            using var outline = new Pen(Color.FromArgb(200, 255, 255, 255), 1.4f);
            graphics.DrawPath(outline, field);
            if (logo == "spark")
                graphics.FillPolygon(Brushes.White, new Point[] { new(16,4), new(19,12), new(27,15), new(19,18), new(16,26), new(13,18), new(5,15), new(13,12) });
            else
            {
                graphics.FillPolygon(Brushes.White, new Point[] { new(7,11), new(15,5), new(23,11) });
                graphics.FillRectangle(Brushes.White, 10, 13, 10, 4);
                graphics.FillPolygon(Brushes.White, new Point[] { new(12,19), new(18,19), new(20,26), new(10,26) });
            }
            using var signal = new SolidBrush(color);
            graphics.FillEllipse(Brushes.White, 20, 20, 12, 12);
            graphics.FillEllipse(signal, 22, 22, 8, 8);
        }
        var handle = bitmap.GetHicon();
        try
        {
            using var icon = Icon.FromHandle(handle);
            return (Icon)icon.Clone();
        }
        finally
        {
            DestroyIcon(handle);
        }
    }

    [DllImport("user32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool DestroyIcon(IntPtr handle);
}
