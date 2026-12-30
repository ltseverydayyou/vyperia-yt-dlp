using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
class Launcher {
    [STAThread]
    static void Main() {
        string dir = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "runtime");
        try {
            var p = Process.Start(new ProcessStartInfo(Path.Combine(dir,"pythonw.exe"), "-I app.py") {
                WorkingDirectory=dir, UseShellExecute=false
            });
            p.WaitForExit();
            if(p.ExitCode==0) return;
        } catch(Exception) {}
        MessageBox.Show("Extract the entire ZIP and check Microsoft Edge WebView2.\nРазархивирайте целия ZIP файл и проверете Microsoft Edge WebView2.", "Vyperia");
    }
}
