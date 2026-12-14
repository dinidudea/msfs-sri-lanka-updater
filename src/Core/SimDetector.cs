using System.Text.RegularExpressions;

namespace SriLankaScenery.Core;

public static partial class SimDetector
{
    [GeneratedRegex(@"^\s*InstalledPackagesPath\s+""([^""]+)""", RegexOptions.IgnoreCase | RegexOptions.Multiline)]
    private static partial Regex InstalledPackagesPathRegex();

    public static string? ParseInstalledPackagesPath(string userCfgPath)
    {
        if (!File.Exists(userCfgPath))
        {
            return null;
        }
        var content = File.ReadAllText(userCfgPath);
        var match = InstalledPackagesPathRegex().Match(content);
        if (!match.Success)
        {
            return null;
        }
        var raw = match.Groups[1].Value.Trim();
        return string.IsNullOrEmpty(raw) ? null : Path.GetFullPath(Environment.ExpandEnvironmentVariables(raw));
    }

    public static IReadOnlyList<(string SimKey, string DisplayName, string Distribution, string CfgPath)> GetCandidateConfigs(
        string? appData = null,
        string? localAppData = null)
    {
        appData ??= Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
        localAppData ??= Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);

        return
        [
            ("msfs2020", "MSFS 2020", "Steam",
                Path.Combine(appData, "Microsoft Flight Simulator", "UserCfg.opt")),
            ("msfs2020", "MSFS 2020", "MS Store / Xbox",
                Path.Combine(localAppData, "Packages", "Microsoft.FlightSimulator_8wekyb3d8bbwe", "LocalCache", "UserCfg.opt")),
            ("msfs2024", "MSFS 2024", "MS Store / Xbox",
                Path.Combine(localAppData, "Packages", "Microsoft.Limitless_8wekyb3d8bbwe", "LocalCache", "UserCfg.opt")),
            ("msfs2024", "MSFS 2024", "Steam",
                Path.Combine(appData, "Microsoft Flight Simulator 2024", "UserCfg.opt")),
        ];
    }

    public static List<SimInstall> DetectInstalls(string? appData = null, string? localAppData = null)
    {
        var results = new List<SimInstall>();
        var seenCommunity = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        foreach (var (simKey, displayName, dist, cfgPath) in GetCandidateConfigs(appData, localAppData))
        {
            var packagesRoot = ParseInstalledPackagesPath(cfgPath);
            if (string.IsNullOrWhiteSpace(packagesRoot))
            {
                continue;
            }
            var communityDir = Path.Combine(packagesRoot, "Community");
            var normalized = Path.GetFullPath(communityDir);
            if (!seenCommunity.Add(normalized))
            {
                continue;
            }
            results.Add(new SimInstall(simKey, displayName, dist, packagesRoot, normalized, cfgPath));
        }

        return results;
    }

    public static bool HasValidCommunityOrTarget(string path) =>
        !string.IsNullOrWhiteSpace(path) && (Directory.Exists(path) || Directory.Exists(Path.GetDirectoryName(path) ?? ""));
}
