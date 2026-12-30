using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows.Forms;

class Launcher {
    [DllImport("kernel32", CharSet=CharSet.Unicode, SetLastError=true)]
    static extern IntPtr LoadLibraryEx(string path, IntPtr file, uint flags);
    [DllImport("kernel32", CharSet=CharSet.Ansi, ExactSpelling=true)]
    static extern IntPtr GetProcAddress(IntPtr lib, string name);
    [UnmanagedFunctionPointer(CallingConvention.Cdecl, CharSet=CharSet.Unicode)]
    delegate int PythonMain(int argc, [MarshalAs(UnmanagedType.LPArray, ArraySubType=UnmanagedType.LPWStr)] string[] argv);

    static string Runtime(Assembly app) {
        string baseDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                      "VyperiaYtDlp", "runtime");
        string path = Path.Combine(baseDir, app.ManifestModule.ModuleVersionId.ToString("N"));
        if (File.Exists(Path.Combine(path,".ready"))) return path;
        string tmp = path + "-" + Guid.NewGuid().ToString("N");
        Directory.CreateDirectory(tmp);
        try {
            using (var stream = app.GetManifestResourceStream("runtime.zip"))
            using (var archive = new ZipArchive(stream, ZipArchiveMode.Read))
                archive.ExtractToDirectory(tmp);
            File.WriteAllText(Path.Combine(tmp,".ready"),"");
            try { Directory.Move(tmp,path); }
            catch(IOException) { if(!File.Exists(Path.Combine(path,".ready"))) throw; }
        } finally {
            if (Directory.Exists(tmp)) Directory.Delete(tmp,true);
        }
        return path;
    }

    [STAThread]
    static int Main(string[] args) {
        bool worker = args.Length == 1 && args[0]=="--worker";
        bool check = args.Length == 1 && args[0]=="--check";
        try {
            var app = Assembly.GetExecutingAssembly();
            string dir = Runtime(app);
            IntPtr lib = LoadLibraryEx(Path.Combine(dir,"python312.dll"), IntPtr.Zero, 0x1100);
            if (lib == IntPtr.Zero) throw new System.ComponentModel.Win32Exception();
            var run = (PythonMain)Marshal.GetDelegateForFunctionPointer(GetProcAddress(lib,"Py_Main"),typeof(PythonMain));
            string[] cmd = {app.Location, "-I", "-B", "-u", Path.Combine(dir,worker?"worker.py":"app.py"), check?"--check":""};
            return run(cmd.Length,cmd);
        } catch(Exception e) {
            if (check || worker) Console.Error.WriteLine(e);
            else MessageBox.Show("Could not start Vyperia. Check free space and Microsoft Edge WebView2.\nПроверете свободното място и Microsoft Edge WebView2.\n"+e.Message,"Vyperia");
            return 1;
        }
    }
}
