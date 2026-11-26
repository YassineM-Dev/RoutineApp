using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows;

namespace DailyRoutineManagerSetup;

public partial class MainWindow : Window
{
    public MainWindow()
    {
        InitializeComponent();
    }

    private void OnInstallClick(object sender, RoutedEventArgs e)
    {
        try
        {
            InstallBtn.IsEnabled = false;
            StatusText.Text = "Installing Daily Routine Manager...";

            string installDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "DailyRoutineManager"
            );
            Directory.CreateDirectory(installDir);

            string exeTarget = Path.Combine(installDir, "DailyRoutineManager.exe");
            string icoTarget = Path.Combine(installDir, "logo.ico");

            ExtractResource("DailyRoutineManager.exe", exeTarget);
            ExtractResource("logo.ico", icoTarget);

            string desktopShortcut = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),
                "Daily Routine Manager.lnk"
            );
            string startMenuShortcut = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.Programs),
                "Daily Routine Manager.lnk"
            );

            CreateShortcut(desktopShortcut, exeTarget, icoTarget, installDir);
            CreateShortcut(startMenuShortcut, exeTarget, icoTarget, installDir);

            StatusText.Text = "Installed successfully! Launching...";
            Process.Start(new ProcessStartInfo(exeTarget) { UseShellExecute = true });
            Close();
        }
        catch (Exception ex)
        {
            InstallBtn.IsEnabled = true;
            StatusText.Text = "Error: " + ex.Message;
        }
    }

    private static void ExtractResource(string resourceName, string destinationPath)
    {
        using var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(resourceName)
            ?? throw new FileNotFoundException($"Embedded resource missing: {resourceName}");
        using var fs = File.Create(destinationPath);
        stream.CopyTo(fs);
    }

    private static void CreateShortcut(string shortcutPath, string targetExe, string iconPath, string workingDir)
    {
        string ps = $"$ws = New-Object -ComObject WScript.Shell; " +
                    $"$s = $ws.CreateShortcut('{shortcutPath.Replace("'", "''")}'); " +
                    $"$s.TargetPath = '{targetExe.Replace("'", "''")}'; " +
                    $"$s.WorkingDirectory = '{workingDir.Replace("'", "''")}'; " +
                    $"$s.IconLocation = '{iconPath.Replace("'", "''")}'; " +
                    $"$s.Save()";
        var psi = new ProcessStartInfo("powershell.exe", $"-NoProfile -ExecutionPolicy Bypass -Command \"{ps}\"")
        {
            CreateNoWindow = true,
            UseShellExecute = false
        };
        using var p = Process.Start(psi);
        p?.WaitForExit(5000);
    }
}
