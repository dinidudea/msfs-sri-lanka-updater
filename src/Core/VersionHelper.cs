using System.Text.RegularExpressions;

namespace SriLankaScenery.Core;

public static partial class VersionHelper
{
    [GeneratedRegex(@"^v?(\d+)(?:\.(\d+))?(?:\.(\d+))?")]
    private static partial Regex VersionRegex();

    public static (int Major, int Minor, int Patch) Parse(string? version)
    {
        if (string.IsNullOrWhiteSpace(version))
        {
            return (0, 0, 0);
        }
        var match = VersionRegex().Match(version.Trim());
        if (!match.Success)
        {
            return (0, 0, 0);
        }
        int major = int.TryParse(match.Groups[1].Value, out var m1) ? m1 : 0;
        int minor = match.Groups[2].Success && int.TryParse(match.Groups[2].Value, out var m2) ? m2 : 0;
        int patch = match.Groups[3].Success && int.TryParse(match.Groups[3].Value, out var m3) ? m3 : 0;
        return (major, minor, patch);
    }

    public static int Compare(string? a, string? b)
    {
        var va = Parse(a);
        var vb = Parse(b);
        int c = va.Major.CompareTo(vb.Major);
        if (c != 0) return c;
        c = va.Minor.CompareTo(vb.Minor);
        if (c != 0) return c;
        return va.Patch.CompareTo(vb.Patch);
    }

    public static bool IsNewer(string? remoteVersion, string? installedVersion)
    {
        if (string.IsNullOrWhiteSpace(installedVersion))
        {
            return !string.IsNullOrWhiteSpace(remoteVersion);
        }
        if (string.IsNullOrWhiteSpace(remoteVersion))
        {
            return false;
        }
        int cmp = Compare(remoteVersion, installedVersion);
        if (cmp != 0)
        {
            return cmp > 0;
        }
        return !string.Equals(
            remoteVersion.Trim().TrimStart('v', 'V'),
            installedVersion.Trim().TrimStart('v', 'V'),
            StringComparison.OrdinalIgnoreCase);
    }
}
