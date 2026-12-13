using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Forms;

sealed class PanelWindow : Form
{
    public PanelWindow(string name)
    {
        Text = AccessibleName = name;
        FormBorderStyle = FormBorderStyle.None;
        StartPosition = FormStartPosition.Manual;
        ShowInTaskbar = false;
        TopMost = true;
        DoubleBuffered = true;
        AutoScaleMode = AutoScaleMode.None;
    }
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams
    {
        get { var p = base.CreateParams; p.ExStyle |= 0x08000000 | 0x80; if (Text == "harnessess indicator") p.ExStyle |= 0x80000; return p; }
    }
}

sealed class Indicator : ApplicationContext
{
    static Color Ink(string kind)
    {
        if (kind.Length == 7 && kind[0] == '#') return ColorTranslator.FromHtml(kind);
        return Color.FromArgb(118, 136, 173);
    }

    static void DrawGlyph(Graphics g, string kind, float scale)
    {
        var saved = g.Save();
        g.ScaleTransform(scale, scale);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        using (var brush = new SolidBrush(Ink(kind))) g.FillEllipse(brush, 2.5f, 2.5f, 11f, 11f);
        g.Restore(saved);
    }

    [StructLayout(LayoutKind.Sequential, Pack=1)]
    struct Blend { public byte Op, Flags, Alpha, Format; }
    [StructLayout(LayoutKind.Sequential)]
    struct Header {
        public int Size, Width, Height; public short Planes, Bits;
        public int Compression, ImageBytes, X, Y, Colors, Important;
    }
    [DllImport("gdi32")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
    [DllImport("gdi32")] static extern IntPtr CreateDIBSection(IntPtr dc, ref Header h, uint usage, out IntPtr bits, IntPtr section, uint offset);
    [DllImport("gdi32")] static extern IntPtr SelectObject(IntPtr dc, IntPtr obj);
    [DllImport("gdi32")] static extern bool DeleteObject(IntPtr obj);
    [DllImport("gdi32")] static extern bool DeleteDC(IntPtr dc);
    [DllImport("user32")] static extern bool UpdateLayeredWindow(IntPtr window, IntPtr dest, ref Point position,
        ref Size size, IntPtr source, ref Point origin, int key, ref Blend blend, int flags);

    void RenderDot()
    {
        var size = dot.Size;
        var h = new Header { Size=40, Width=size.Width, Height=-size.Height, Planes=1, Bits=32 };
        IntPtr dc = CreateCompatibleDC(IntPtr.Zero), bits;
        IntPtr dib = CreateDIBSection(dc, ref h, 0, out bits, IntPtr.Zero, 0);
        if (dib == IntPtr.Zero) { DeleteDC(dc); return; }
        IntPtr old = SelectObject(dc, dib);
        try {
            using (var bitmap = new Bitmap(size.Width, size.Height, size.Width*4,
                System.Drawing.Imaging.PixelFormat.Format32bppPArgb, bits))
            using (var g = Graphics.FromImage(bitmap)) {
                g.Clear(Color.Transparent); DrawGlyph(g, state, dpi/96f); g.Flush();
            }
            Point pos = dot.Location, origin = Point.Empty;
            var blend = new Blend { Alpha=255, Format=1 };
            UpdateLayeredWindow(dot.Handle, IntPtr.Zero, ref pos, ref size, dc, ref origin, 0, ref blend, 2);
        } finally { SelectObject(dc, old); DeleteObject(dib); DeleteDC(dc); }
    }

    static void Preview(string path)
    {
        string[] states = { "#A0A5A9", "#189763", "#7688AD", "#C4A7E7" };
        using (var bitmap = new Bitmap(states.Length * 52, 82))
        using (var g = Graphics.FromImage(bitmap)) {
            g.Clear(Color.White);
            for (int i = 0; i < states.Length; i++) {
                g.ResetTransform(); g.TranslateTransform(i * 52 + 10, 7); DrawGlyph(g, states[i], 2f);
                g.ResetTransform(); g.TranslateTransform(i * 52 + 18, 53); DrawGlyph(g, states[i], 1f);
            }
            bitmap.Save(path, System.Drawing.Imaging.ImageFormat.Png);
        }
    }
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr window);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out int process);
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr mode);

    readonly PanelWindow dot = new PanelWindow("harnessess indicator");
    readonly PanelWindow hint = new PanelWindow("harnessess activity");
    readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
    readonly EventWaitHandle stop;
    string message = "", state = "";
    IntPtr attached;
    bool busy;
    DateTime refreshed, next;
    int dpi = 96;
    int hintDpi;

    Indicator(EventWaitHandle stopSignal)
    {
        stop = stopSignal;
        hint.BackColor = Color.FromArgb(22, 22, 24);
        hint.Paint += delegate(object sender, PaintEventArgs e) {
            TextRenderer.DrawText(e.Graphics, message, hint.Font, hint.ClientRectangle, Color.White,
                TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.NoPadding);
        };
        // Create the dispatcher handle without showing or activating a window.
        var handle = dot.Handle;
        timer.Interval = 90;
        timer.Tick += delegate { Tick(); };
        timer.Start();
    }

    int S(int n) { return (int)Math.Round(n * dpi / 96.0); }
    void PlaceHint()
    {
        if (hintDpi != dpi) {
            Font previous = hintDpi == 0 ? null : hint.Font;
            hint.Font = new Font("Microsoft YaHei UI", S(13), FontStyle.Regular, GraphicsUnit.Pixel);
            if (previous != null) previous.Dispose();
            hintDpi = dpi;
        }
        var textSize = TextRenderer.MeasureText(message, hint.Font);
        int width = textSize.Width + S(24), height = textSize.Height + S(14);
        if (hint.Size != new Size(width, height)) {
            int d = Math.Min(height, S(22));
            using (var corners = new GraphicsPath()) {
                corners.AddArc(0, 0, d, d, 180, 90);
                corners.AddArc(width-d, 0, d, d, 270, 90);
                corners.AddArc(width-d, height-d, d, d, 0, 90);
                corners.AddArc(0, height-d, d, d, 90, 90);
                corners.CloseFigure();
                var previous = hint.Region;
                hint.Region = new Region(corners);
                if (previous != null) previous.Dispose();
            }
        }
        var work = Screen.FromControl(dot).WorkingArea;
        hint.SetBounds(Math.Max(work.Left, Math.Min(dot.Left + dot.Width / 2 - width / 2, work.Right - width)),
            dot.Top - height - S(6), width, height);
    }
    void Conceal() { dot.Hide(); hint.Hide(); attached = IntPtr.Zero; }

    static bool IsHost(IntPtr hwnd)
    {
        if (hwnd == IntPtr.Zero || IsIconic(hwnd)) return false;
        int pid;
        GetWindowThreadProcessId(hwnd, out pid);
        try {
            using (var process = Process.GetProcessById(pid)) {
                return String.Equals(process.ProcessName, "ChatGPT", StringComparison.OrdinalIgnoreCase)
                    || String.Equals(process.ProcessName, "Codex", StringComparison.OrdinalIgnoreCase);
            }
        } catch (ArgumentException) { return false; }
    }

    void Tick()
    {
        if (stop.WaitOne(0)) { ExitThread(); return; }
        var hwnd = GetForegroundWindow();
        if (!IsHost(hwnd)) { Conceal(); return; }
        if (attached != hwnd || (DateTime.UtcNow - refreshed).TotalSeconds > 2) Conceal();
        if (!busy && DateTime.UtcNow >= next) {
            busy = true;
            var worker = new Thread(delegate() { Locate(hwnd); });
            worker.IsBackground = true;
            worker.Start();
        }
        if (dot.Visible && dot.Bounds.Contains(Cursor.Position)) {
            if (!hint.Visible) hint.Show();
        } else hint.Hide();
    }

    static AutomationElement By(AutomationElement el, AutomationProperty prop, object match)
    {
        return el.FindFirst(TreeScope.Descendants, new PropertyCondition(prop, match));
    }

    static System.Windows.Rect Anchor(AutomationElement doc)
    {
        var images = doc.FindAll(TreeScope.Descendants, new PropertyCondition(
            AutomationElement.ControlTypeProperty, ControlType.Image));
        System.Windows.Rect result = System.Windows.Rect.Empty;
        foreach (AutomationElement image in images) {
            var p = image.Current;
            var name = (p.Name ?? "").ToLowerInvariant();
            if (p.IsOffscreen || !(name.StartsWith("上下文用量") || name.StartsWith("上下文使用")
                || name.StartsWith("context usage") || name.StartsWith("context window")
                || name.StartsWith("context used"))) continue;
            if (p.BoundingRectangle.IsEmpty) continue;
            if (!result.IsEmpty) return System.Windows.Rect.Empty;
            result = p.BoundingRectangle;
        }
        return result;
    }

    void Locate(IntPtr hwnd)
    {
        var rect = System.Windows.Rect.Empty;
        string kind = "unknown", label = "状态未知";
        bool eof = false;
        try {
            var root = AutomationElement.FromHandle(hwnd);
            var doc = By(root, AutomationElement.AutomationIdProperty, "RootWebArea");
            if (doc != null) {
                string title = doc.Current.Name;
                rect = Anchor(doc);
                if (!rect.IsEmpty) {
                    Console.WriteLine(Convert.ToBase64String(Encoding.UTF8.GetBytes(title)));
                    Console.Out.Flush();
                    var line = Console.ReadLine();
                    if (line == null) eof = true;
                    else {
                        var fields = line.Split('\t');
                        kind = fields[0];
                        label = Encoding.UTF8.GetString(Convert.FromBase64String(fields[1]));
                    }
                    if (doc.Current.Name != title) rect = System.Windows.Rect.Empty;
                }
            }
        } catch (Exception) { rect = System.Windows.Rect.Empty; }
        if (!dot.IsDisposed) {
            dot.BeginInvoke((Action)delegate {
                busy = false;
                next = DateTime.UtcNow.AddMilliseconds(290);
                if (eof) { ExitThread(); return; }
                if (rect.IsEmpty || GetForegroundWindow() != hwnd) { Conceal(); return; }
                attached = hwnd;
                refreshed = DateTime.UtcNow;
                dpi = (int)GetDpiForWindow(hwnd);
                dot.SetBounds((int)rect.Left - S(20), (int)(rect.Top + rect.Height / 2) - S(8), S(16), S(16));
                if (message != label || state != kind) {
                    state = kind; message = label; hint.AccessibleDescription = label; dot.AccessibleDescription = label;
                    hint.Invalidate();
                }
                PlaceHint();
                if (!dot.Visible) dot.Show();
                RenderDot();
            });
        }
    }

    protected override void ExitThreadCore()
    {
        timer.Stop(); hint.Close(); dot.Close(); base.ExitThreadCore();
    }

    [STAThread]
    static void Main(string[] args)
    {
        if (args.Length == 2 && args[0] == "--preview") { Preview(args[1]); return; }
        try { SetProcessDpiAwarenessContext(new IntPtr(-4)); } catch (EntryPointNotFoundException) {}
        bool fresh;
        using (var guard = new Mutex(true, @"Local\HarnessessDesktopIndicator", out fresh)) {
            if (!fresh) return;
            using (var stop = new EventWaitHandle(false, EventResetMode.ManualReset, @"Local\HarnessessDesktopIndicatorStop")) {
                Application.EnableVisualStyles();
                Application.Run(new Indicator(stop));
            }
        }
    }
}
