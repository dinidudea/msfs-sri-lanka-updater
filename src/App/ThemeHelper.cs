using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Media;
using Microsoft.Win32;
using WpfApp = System.Windows.Application;
using WpfColor = System.Windows.Media.Color;

namespace SriLankaScenery.App;

public static class ThemeHelper
{
    private const int DWMWA_USE_IMMERSIVE_DARK_MODE = 20;
    private const int DWMWA_WINDOW_CORNER_PREFERENCE = 33;
    private const int DWMWA_SYSTEMBACKDROP_TYPE = 38;
    private const int DWMSBT_MAINWINDOW = 2; // Mica
    private const int DWMWCP_ROUND = 2;

    [DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr hwnd, int dwAttribute, ref int pvAttribute, int cbAttribute);

    public static bool IsWindowsDarkMode()
    {
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(
                @"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", writable: false);
            var val = key?.GetValue("AppsUseLightTheme");
            return val is int i && i == 0;
        }
        catch
        {
            return false;
        }
    }

    public static void ApplyResources(ResourceDictionary resources, bool isDark)
    {
        if (isDark)
        {
            SetBrush(resources, "WindowFallbackBg", WpfColor.FromRgb(0x20, 0x20, 0x20));
            SetBrush(resources, "CardBg", WpfColor.FromRgb(0x2B, 0x2B, 0x2B));
            SetBrush(resources, "CardSubtleBg", WpfColor.FromRgb(0x25, 0x25, 0x25));
            SetBrush(resources, "CardBorder", WpfColor.FromRgb(0x3D, 0x3D, 0x3D));
            SetBrush(resources, "TextPrimary", WpfColor.FromRgb(0xF8, 0xFA, 0xFC));
            SetBrush(resources, "TextSecondary", WpfColor.FromRgb(0xB4, 0xBF, 0xCE));
            SetBrush(resources, "AccentBg", WpfColor.FromRgb(0x38, 0xBD, 0xF8));
            SetBrush(resources, "AccentHoverBg", WpfColor.FromRgb(0x7D, 0xD3, 0xFC));
            SetBrush(resources, "AccentFg", WpfColor.FromRgb(0x0B, 0x17, 0x24));
            SetBrush(resources, "SecondaryBtnBg", WpfColor.FromRgb(0x36, 0x36, 0x36));
            SetBrush(resources, "SecondaryBtnBorder", WpfColor.FromRgb(0x4D, 0x4D, 0x4D));
            SetBrush(resources, "DangerBg", WpfColor.FromRgb(0x4C, 0x1D, 0x24));
            SetBrush(resources, "DangerFg", WpfColor.FromRgb(0xFC, 0xA5, 0xA5));
            SetBrush(resources, "LogBg", WpfColor.FromRgb(0x16, 0x18, 0x1D));
            SetBrush(resources, "LogFg", WpfColor.FromRgb(0xD1, 0xD5, 0xDB));
        }
        else
        {
            SetBrush(resources, "WindowFallbackBg", WpfColor.FromRgb(0xF3, 0xF3, 0xF3));
            SetBrush(resources, "CardBg", WpfColor.FromRgb(0xFF, 0xFF, 0xFF));
            SetBrush(resources, "CardSubtleBg", WpfColor.FromRgb(0xF9, 0xFA, 0xFB));
            SetBrush(resources, "CardBorder", WpfColor.FromRgb(0xE2, 0xE8, 0xF0));
            SetBrush(resources, "TextPrimary", WpfColor.FromRgb(0x0F, 0x17, 0x2A));
            SetBrush(resources, "TextSecondary", WpfColor.FromRgb(0x47, 0x55, 0x69));
            SetBrush(resources, "AccentBg", WpfColor.FromRgb(0x0B, 0x4F, 0x6C));
            SetBrush(resources, "AccentHoverBg", WpfColor.FromRgb(0x0E, 0x66, 0x8A));
            SetBrush(resources, "AccentFg", WpfColor.FromRgb(0xFF, 0xFF, 0xFF));
            SetBrush(resources, "SecondaryBtnBg", WpfColor.FromRgb(0xFF, 0xFF, 0xFF));
            SetBrush(resources, "SecondaryBtnBorder", WpfColor.FromRgb(0xCB, 0xD5, 0xE1));
            SetBrush(resources, "DangerBg", WpfColor.FromRgb(0xFE, 0xE2, 0xE2));
            SetBrush(resources, "DangerFg", WpfColor.FromRgb(0x99, 0x1B, 0x1B));
            SetBrush(resources, "LogBg", WpfColor.FromRgb(0x0F, 0x17, 0x2A));
            SetBrush(resources, "LogFg", WpfColor.FromRgb(0xE2, 0xE8, 0xF0));
        }
    }

    public static void ApplyWindowBackdrop(Window window)
    {
        var isDark = IsWindowsDarkMode();
        if (WpfApp.Current is not null)
        {
            ApplyResources(WpfApp.Current.Resources, isDark);
        }

        var helper = new WindowInteropHelper(window);
        var hwnd = helper.Handle;
        if (hwnd == IntPtr.Zero)
        {
            return;
        }

        try
        {
            int darkVal = isDark ? 1 : 0;
            DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ref darkVal, sizeof(int));

            int roundVal = DWMWCP_ROUND;
            DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ref roundVal, sizeof(int));

            // Apply Mica backdrop on Windows 11 22H2+ (build 22621+)
            if (Environment.OSVersion.Version.Build >= 22621)
            {
                if (HwndSource.FromHwnd(hwnd)?.CompositionTarget is HwndTarget target)
                {
                    target.BackgroundColor = WpfColor.FromArgb(0, 0, 0, 0);
                }
                int mica = DWMSBT_MAINWINDOW;
                int hr = DwmSetWindowAttribute(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, ref mica, sizeof(int));
                window.Background = hr == 0
                    ? System.Windows.Media.Brushes.Transparent
                    : (System.Windows.Media.Brush)WpfApp.Current!.Resources["WindowFallbackBg"];
            }
            else
            {
                window.Background = (System.Windows.Media.Brush)WpfApp.Current!.Resources["WindowFallbackBg"];
            }
        }
        catch
        {
            window.Background = (System.Windows.Media.Brush)WpfApp.Current!.Resources["WindowFallbackBg"];
        }
    }

    private static void SetBrush(ResourceDictionary res, string key, WpfColor color)
    {
        var brush = new SolidColorBrush(color);
        brush.Freeze();
        res[key] = brush;
    }
}
