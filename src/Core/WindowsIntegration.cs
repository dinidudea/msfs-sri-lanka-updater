using System.Drawing;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using System.Text;
using System.Windows.Forms;
using Microsoft.Win32;

namespace SriLankaScenery.Core;

public static class WindowsIntegration
{
    public static bool IsStartOnBootEnabled()
    {
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(AppConstants.RunRegistrySubKey, writable: false);
            var val = key?.GetValue(AppConstants.RunRegistryValueName) as string;
            return !string.IsNullOrWhiteSpace(val);
        }
        catch
        {
            return false;
        }
    }

    public static void SetStartOnBoot(bool enabled, string? exePath = null)
    {
        using var key = Registry.CurrentUser.OpenSubKey(AppConstants.RunRegistrySubKey, writable: true)
            ?? Registry.CurrentUser.CreateSubKey(AppConstants.RunRegistrySubKey, writable: true);

        if (enabled)
        {
            var resolved = ResolveInstalledOrCurrentExe(exePath);
            key.SetValue(AppConstants.RunRegistryValueName, $"\"{resolved}\" --boot-check", RegistryValueKind.String);
        }
        else
        {
            if (key.GetValue(AppConstants.RunRegistryValueName) is not null)
            {
                key.DeleteValue(AppConstants.RunRegistryValueName, throwOnMissingValue: false);
            }
        }
    }

    public static string InstallToLocalAppDataAndStartMenu(string? currentExePath = null)
    {
        var sourcePath = currentExePath ?? Environment.ProcessPath;
        if (string.IsNullOrWhiteSpace(sourcePath) || !File.Exists(sourcePath))
        {
            throw new FileNotFoundException("Cannot locate running executable to install.");
        }

        Directory.CreateDirectory(AppConstants.LocalDataDir);
        var destPath = AppConstants.InstalledExePath;
        if (!string.Equals(Path.GetFullPath(sourcePath), Path.GetFullPath(destPath), StringComparison.OrdinalIgnoreCase))
        {
            File.Copy(sourcePath, destPath, overwrite: true);
        }

        var programsDir = Environment.GetFolderPath(Environment.SpecialFolder.Programs);
        var shortcutPath = Path.Combine(programsDir, $"{AppConstants.ShortcutDisplayName}.lnk");
        CreateShortcut(
            shortcutPath,
            destPath,
            arguments: "",
            workingDirectory: AppConstants.LocalDataDir,
            description: AppConstants.AppTitle);

        if (IsStartOnBootEnabled())
        {
            SetStartOnBoot(true, destPath);
        }

        return shortcutPath;
    }

    public static string ResolveInstalledOrCurrentExe(string? explicitPath = null)
    {
        if (!string.IsNullOrWhiteSpace(explicitPath))
        {
            return Path.GetFullPath(explicitPath);
        }
        if (File.Exists(AppConstants.InstalledExePath))
        {
            return AppConstants.InstalledExePath;
        }
        return Environment.ProcessPath ?? AppConstants.InstalledExePath;
    }

    public static void ShowBalloonNotification(string title, string message, int timeoutMs = 8000)
    {
        try
        {
            using var icon = ExtractSelfIcon() ?? SystemIcons.Information;
            using var notify = new NotifyIcon
            {
                Icon = icon,
                Visible = true,
                BalloonTipTitle = title,
                BalloonTipText = message,
                BalloonTipIcon = ToolTipIcon.Info
            };
            notify.ShowBalloonTip(timeoutMs);
            Application.DoEvents();
            Thread.Sleep(Math.Min(timeoutMs, 3500));
            notify.Visible = false;
        }
        catch
        {
            // Non-fatal in headless / CI sessions
        }
    }

    private static Icon? ExtractSelfIcon()
    {
        var exe = Environment.ProcessPath;
        if (!string.IsNullOrWhiteSpace(exe) && File.Exists(exe))
        {
            try
            {
                return Icon.ExtractAssociatedIcon(exe);
            }
            catch
            {
                return null;
            }
        }
        return null;
    }

    public static void CreateShortcut(
        string shortcutPath,
        string targetPath,
        string arguments,
        string workingDirectory,
        string description)
    {
        var link = (IShellLinkW)new ShellLink();
        link.SetPath(targetPath);
        if (!string.IsNullOrEmpty(arguments))
        {
            link.SetArguments(arguments);
        }
        if (!string.IsNullOrEmpty(workingDirectory))
        {
            link.SetWorkingDirectory(workingDirectory);
        }
        link.SetDescription(description);
        link.SetIconLocation(targetPath, 0);

        var file = (IPersistFile)link;
        file.Save(shortcutPath, true);
    }

    [ComImport]
    [Guid("00021401-0000-0000-C000-000000000046")]
    private class ShellLink
    {
    }

    [ComImport]
    [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    [Guid("000214F9-0000-0000-C000-000000000046")]
    private interface IShellLinkW
    {
        void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder pszFile, int cchMaxPath, IntPtr pfd, int fFlags);
        void GetIDList(out IntPtr ppidl);
        void SetIDList(IntPtr pidl);
        void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder pszName, int cchMaxName);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string pszName);
        void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder pszDir, int cchMaxPath);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string pszDir);
        void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder pszArgs, int cchMaxPath);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string pszArgs);
        void GetHotkey(out short pwHotkey);
        void SetHotkey(short wHotkey);
        void GetShowCmd(out int piShowCmd);
        void SetShowCmd(int iShowCmd);
        void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder pszIconPath, int cchIconPath, out int piIcon);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string pszIconPath, int iIcon);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string pszPathRel, int dwReserved);
        void Resolve(IntPtr hwnd, int fFlags);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string pszFile);
    }
}
