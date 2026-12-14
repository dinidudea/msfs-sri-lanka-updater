using System.Reflection;

namespace SriLankaScenery.Core;

public static class AppConstants
{
    public const string AppTitle = "Sri Lanka MSFS Scenery Installer & Auto-Updater";
    public const string PackageId = "dinidu-scenery-srilanka";
    public const string SceneryRepo = "dinidudea/msfs-sri-lanka-scenery";
    public const string UpdaterRepo = "dinidudea/msfs-sri-lanka-updater";

    public const string DefaultCatalogUrl =
        $"https://raw.githubusercontent.com/{SceneryRepo}/main/catalog.json";

    public const string LegacyStateFileName = ".dinidu-srilanka-state.json";
    public const string MultiAssetStateFileName = ".dinidu-srilanka-assets.json";

    public const string RunRegistrySubKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    public const string RunRegistryValueName = "SriLankaSceneryInstaller";

    public const string AppFolderName = "SriLankaSceneryUpdater";
    public const string ExecutableFileName = "SriLankaSceneryInstaller.exe";
    public const string ShortcutDisplayName = "Sri Lanka Scenery Updater";

    public static string AppVersion
    {
        get
        {
            var info = Assembly.GetExecutingAssembly()
                .GetCustomAttribute<AssemblyInformationalVersionAttribute>()?.InformationalVersion;
            if (!string.IsNullOrWhiteSpace(info))
            {
                var plusIdx = info.IndexOf('+');
                return plusIdx >= 0 ? info[..plusIdx] : info;
            }
            return "0.3.0";
        }
    }

    public static string LocalDataDir => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
        AppFolderName);

    public static string ConfigFilePath => Path.Combine(LocalDataDir, "config.json");

    public static string InstalledExePath => Path.Combine(LocalDataDir, ExecutableFileName);
}
