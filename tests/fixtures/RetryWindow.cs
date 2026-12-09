using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

// Live acceptance fixture. Each reopened window reads its order rows from disk.
class RetryWindow : Form {
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr handle, int message, IntPtr w, IntPtr l);
    readonly Button save = new Button();
    readonly Label result = new Label();
    readonly string store;
    readonly bool duplicate;
    public RetryWindow(string store, bool duplicate) {
        this.store = store;
        this.duplicate = duplicate;
        Text = "harnessess acceptance fixture";
        Font = new Font("Segoe UI", 12);
        ClientSize = new Size(440, 238);
        StartPosition = FormStartPosition.Manual;
        Location = new Point(-1800, 40);
        ShowInTaskbar = false;
        var heading = new Label { Text="Order 42", Font=new Font("Segoe UI",21), Bounds=new Rectangle(24,17,390,46) };
        save.Text = "Retry save";
        save.SetBounds(24,77,155,42);
        result.SetBounds(24,145,395,58);
        Controls.AddRange(new Control[] { heading, save, result });
        save.Click += delegate {
            File.AppendAllLines(store, duplicate ? new string[]{"42", "42"} : new string[]{"42"});
            ReadRows();
        };
        ReadRows();
        Show();
    }
    void ReadRows() { result.Text = "Saved rows for order 42: " + File.ReadAllLines(store).Length; }
    [STAThread] static void Main(string[] args) {
        string folder = args[0], version = args[1], store = Path.Combine(folder,"rows.txt");
        bool duplicate = version == "before";
        File.WriteAllText(store,"");
        Application.EnableVisualStyles();
        RetryWindow page = new RetryWindow(store,duplicate);
        var times = new List<long>();
        var clock = Stopwatch.StartNew();
        try {
            for (int i=0; i<32; i++) {
                if (i==7 || i==11) SendMessage(page.save.Handle, i==7?0x201:0x202, new IntPtr(i==7?1:0),new IntPtr(0x000C0014));
                if (i==22) { page.Dispose(); page = new RetryWindow(store,duplicate); }
                Application.DoEvents();
                page.Update();
                using(var bitmap = new Bitmap(page.Width,page.Height)) {
                    page.DrawToBitmap(bitmap,new Rectangle(0,0,page.Width,page.Height));
                    bitmap.Save(Path.Combine(folder,"frame-"+i.ToString("D2")+".png"),ImageFormat.Png);
                }
                times.Add(clock.ElapsedMilliseconds);
                Thread.Sleep(100);
            }
            if (page.result.Text != "Saved rows for order 42: "+(duplicate?2:1)) throw new Exception(page.result.Text);
            File.WriteAllText(Path.Combine(folder,"timestamps.json"),"["+String.Join(",",times)+"]");
            Console.WriteLine(version+" | clicked Retry save | reopened order 42 | "+page.result.Text);
        } finally { page.Dispose(); }
    }
}
