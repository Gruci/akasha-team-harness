// A double-click entry point for Windows. The Python source is embedded at build time.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("Akasha Join")]
[assembly: AssemblyVersion("2.5.0.0")]

class Launcher {
    [STAThread]
    static int Main(string[] args) {
        bool test = args.Length == 1 && args[0] == "--self-test";
        var windows = Environment.GetFolderPath(Environment.SpecialFolder.Windows);
        var py = Path.Combine(windows, "py.exe");
        if (!File.Exists(py)) py = "py.exe";
        // The helper must start even when the computer does not have Python yet.
        Directory.SetCurrentDirectory(windows);
        try {
            var start = new ProcessStartInfo(py, "-3 -I -X utf8 -" + (test ? " --self-test" : "")) {
                UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true,
                RedirectStandardError = true, WorkingDirectory = windows
            };
            using (var process = Process.Start(start))
            using (var source = Assembly.GetExecutingAssembly().GetManifestResourceStream("join.py")) {
                source.CopyTo(process.StandardInput.BaseStream);
                process.StandardInput.Close();
                string errors = process.StandardError.ReadToEnd();
                process.WaitForExit();
                if (process.ExitCode == 0) return 0;
                if (test) Console.Error.WriteLine(errors);
            }
        } catch (System.ComponentModel.Win32Exception) {
            // Missing launcher.
        } catch (IOException) {
            // The launcher could not start the interpreter.
        }
        if (!test) {
            bool ko = System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "ko";
            string message = ko
                ? "설치 도우미를 시작할 수 없습니다. Python 3.11 이상과 py 런처, Tcl/Tk가 필요합니다. Python 다운로드 페이지를 열까요?"
                : "Could not start Akasha Join. Python 3.11 or later with the py launcher and Tcl/Tk is required. Open the Python downloads page?";
            if (MessageBox.Show(message, "Akasha", MessageBoxButtons.YesNo, MessageBoxIcon.Information)
                == DialogResult.Yes) Process.Start("https://www.python.org/downloads/windows/");
        }
        return 1;
    }
}
