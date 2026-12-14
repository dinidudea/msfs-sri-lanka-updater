using System.IO.Compression;
using System.Text.Json;

namespace SriLankaScenery.Core;

public static class PackageInstaller
{
    public static Dictionary<string, InstalledAssetState> ReadInstalledAssetsState(string communityDir)
    {
        var result = new Dictionary<string, InstalledAssetState>(StringComparer.OrdinalIgnoreCase);

        var multiPath = Path.Combine(communityDir, AppConstants.MultiAssetStateFileName);
        if (File.Exists(multiPath))
        {
            try
            {
                var parsed = JsonSerializer.Deserialize<MultiAssetStateFile>(
                    File.ReadAllText(multiPath), JsonDefaults.Options);
                if (parsed?.Assets is not null)
                {
                    foreach (var kv in parsed.Assets)
                    {
                        result[kv.Key] = kv.Value;
                    }
                }
            }
            catch
            {
                // Ignore corrupt state file and allow legacy check
            }
        }

        var legacyPath = Path.Combine(communityDir, AppConstants.LegacyStateFileName);
        if (!result.ContainsKey(AppConstants.PackageId) && File.Exists(legacyPath))
        {
            try
            {
                var legacy = JsonSerializer.Deserialize<InstalledAssetState>(
                    File.ReadAllText(legacyPath), JsonDefaults.Options);
                if (legacy is not null && !string.IsNullOrWhiteSpace(legacy.Version))
                {
                    if (string.IsNullOrWhiteSpace(legacy.PackageId))
                    {
                        legacy.PackageId = AppConstants.PackageId;
                    }
                    result[AppConstants.PackageId] = legacy;
                }
            }
            catch
            {
                // Ignore corrupt legacy state
            }
        }

        return result;
    }

    public static void WriteInstalledAssetState(
        string communityDir,
        string assetId,
        InstalledAssetState assetState)
    {
        Directory.CreateDirectory(communityDir);
        var current = ReadInstalledAssetsState(communityDir);
        current[assetId] = assetState;

        var multiFile = new MultiAssetStateFile
        {
            SchemaVersion = "1.0.0",
            Assets = current
        };
        File.WriteAllText(
            Path.Combine(communityDir, AppConstants.MultiAssetStateFileName),
            JsonSerializer.Serialize(multiFile, JsonDefaults.IndentedOptions));

        if (string.Equals(assetId, AppConstants.PackageId, StringComparison.OrdinalIgnoreCase))
        {
            File.WriteAllText(
                Path.Combine(communityDir, AppConstants.LegacyStateFileName),
                JsonSerializer.Serialize(assetState, JsonDefaults.IndentedOptions));
        }
    }

    public static CatalogEvaluation EvaluateCatalogUpdates(
        CatalogDocument catalog,
        IReadOnlyDictionary<string, InstalledAssetState> installedMap,
        UserConfig config)
    {
        var selected = new HashSet<string>(config.SelectedAssetIds, StringComparer.OrdinalIgnoreCase);
        var known = new HashSet<string>(config.KnownAssetIds, StringComparer.OrdinalIgnoreCase);

        var newAssets = new List<CatalogAsset>();
        var updatedAssets = new List<CatalogAsset>();
        var upToDateAssets = new List<CatalogAsset>();
        var availableNotSelected = new List<CatalogAsset>();

        foreach (var asset in catalog.Assets)
        {
            installedMap.TryGetValue(asset.Id, out var inst);
            bool isInstalled = inst is not null && !string.IsNullOrWhiteSpace(inst.Version);
            bool isKnown = known.Contains(asset.Id);
            bool isSelected = selected.Contains(asset.Id);

            if (!isInstalled && !isKnown && (known.Count > 0 || selected.Count > 0 || installedMap.Count > 0))
            {
                newAssets.Add(asset);
                continue;
            }

            if (isInstalled)
            {
                if (VersionHelper.IsNewer(asset.Version, inst!.Version))
                {
                    updatedAssets.Add(asset);
                }
                else
                {
                    upToDateAssets.Add(asset);
                }
            }
            else if (isSelected)
            {
                updatedAssets.Add(asset);
            }
            else
            {
                availableNotSelected.Add(asset);
            }
        }

        return new CatalogEvaluation(newAssets, updatedAssets, upToDateAssets, availableNotSelected);
    }

    public static AssetStatusKind GetAssetDisplayStatus(
        CatalogAsset asset,
        IReadOnlyDictionary<string, InstalledAssetState> installedMap,
        UserConfig config)
    {
        if (installedMap.TryGetValue(asset.Id, out var inst) && !string.IsNullOrWhiteSpace(inst.Version))
        {
            return VersionHelper.IsNewer(asset.Version, inst.Version)
                ? AssetStatusKind.UpdateAvailable
                : AssetStatusKind.UpToDate;
        }

        if (config.KnownAssetIds.Count > 0 &&
            !config.KnownAssetIds.Contains(asset.Id, StringComparer.OrdinalIgnoreCase))
        {
            return AssetStatusKind.NewInCatalog;
        }

        return AssetStatusKind.Available;
    }

    public static void ExtractZipSafely(string zipPath, string destinationDir)
    {
        Directory.CreateDirectory(destinationDir);
        var destFull = Path.GetFullPath(destinationDir);
        if (!destFull.EndsWith(Path.DirectorySeparatorChar))
        {
            destFull += Path.DirectorySeparatorChar;
        }

        using var archive = ZipFile.OpenRead(zipPath);
        foreach (var entry in archive.Entries)
        {
            if (string.IsNullOrEmpty(entry.FullName))
            {
                continue;
            }

            var relative = entry.FullName.Replace('/', Path.DirectorySeparatorChar);
            var targetPath = Path.GetFullPath(Path.Combine(destFull, relative));

            if (!targetPath.StartsWith(destFull, StringComparison.OrdinalIgnoreCase))
            {
                throw new InvalidDataException(
                    $"Blocked unsafe zip entry path (Zip Slip): '{entry.FullName}'.");
            }

            if (entry.FullName.EndsWith('/') || entry.FullName.EndsWith('\\'))
            {
                Directory.CreateDirectory(targetPath);
            }
            else
            {
                var parent = Path.GetDirectoryName(targetPath);
                if (!string.IsNullOrEmpty(parent))
                {
                    Directory.CreateDirectory(parent);
                }
                entry.ExtractToFile(targetPath, overwrite: true);
            }
        }
    }

    public static string LocatePackageRoot(string extractedDir, string packageId)
    {
        var direct = Path.Combine(extractedDir, packageId);
        if (Directory.Exists(direct) && File.Exists(Path.Combine(direct, "manifest.json")))
        {
            return direct;
        }

        if (File.Exists(Path.Combine(extractedDir, "manifest.json")))
        {
            return extractedDir;
        }

        foreach (var dir in Directory.EnumerateDirectories(extractedDir))
        {
            if (File.Exists(Path.Combine(dir, "manifest.json")))
            {
                return dir;
            }
        }

        var topDirs = Directory.GetDirectories(extractedDir);
        var topFiles = Directory.GetFiles(extractedDir);
        if (topDirs.Length == 1 && topFiles.Length == 0)
        {
            return topDirs[0];
        }

        throw new DirectoryNotFoundException(
            $"Could not locate MSFS package folder (manifest.json) for '{packageId}' inside archive.");
    }

    public static void InstallFromArchive(
        string zipPath,
        string communityDir,
        CatalogAsset asset,
        string? verifiedSha256 = null)
    {
        Directory.CreateDirectory(communityDir);

        var tempRoot = Path.Combine(communityDir, $".tmp-{asset.Id}-{Guid.NewGuid():N}");
        var extractedDir = Path.Combine(tempRoot, "extracted");
        var packageId = string.IsNullOrWhiteSpace(asset.Id) ? AppConstants.PackageId : asset.Id;
        var targetDir = Path.Combine(communityDir, packageId);
        var backupDir = Path.Combine(communityDir, $".bak-{packageId}-{Guid.NewGuid():N}");

        bool movedExistingToBackup = false;
        try
        {
            ExtractZipSafely(zipPath, extractedDir);
            var sourcePackageDir = LocatePackageRoot(extractedDir, packageId);

            if (Directory.Exists(targetDir))
            {
                if (IsReparsePoint(targetDir))
                {
                    // Unlink NTFS junction safely without touching dev Packages\ files
                    Directory.Delete(targetDir, recursive: false);
                }
                else
                {
                    Directory.Move(targetDir, backupDir);
                    movedExistingToBackup = true;
                }
            }

            Directory.Move(sourcePackageDir, targetDir);

            if (movedExistingToBackup && Directory.Exists(backupDir))
            {
                SafeDeleteDirectory(backupDir);
                movedExistingToBackup = false;
            }

            var state = new InstalledAssetState
            {
                PackageId = packageId,
                Version = asset.Version,
                Sha256 = string.IsNullOrWhiteSpace(verifiedSha256) ? asset.Sha256 : verifiedSha256,
                ActiveCellsCount = asset.Cells.Count,
                InstalledAt = DateTime.UtcNow.ToString("O")
            };
            WriteInstalledAssetState(communityDir, packageId, state);
        }
        catch
        {
            if (movedExistingToBackup && Directory.Exists(backupDir) && !Directory.Exists(targetDir))
            {
                try { Directory.Move(backupDir, targetDir); } catch { }
            }
            throw;
        }
        finally
        {
            SafeDeleteDirectory(tempRoot);
        }
    }

    public static bool UninstallPackage(string communityDir, string packageId = AppConstants.PackageId)
    {
        bool removedAnything = false;
        var targetDir = Path.Combine(communityDir, packageId);
        if (Directory.Exists(targetDir))
        {
            if (IsReparsePoint(targetDir))
            {
                Directory.Delete(targetDir, recursive: false);
            }
            else
            {
                Directory.Delete(targetDir, recursive: true);
            }
            removedAnything = true;
        }

        var current = ReadInstalledAssetsState(communityDir);
        if (current.Remove(packageId))
        {
            var multiPath = Path.Combine(communityDir, AppConstants.MultiAssetStateFileName);
            if (current.Count > 0)
            {
                var multiFile = new MultiAssetStateFile { SchemaVersion = "1.0.0", Assets = current };
                File.WriteAllText(multiPath, JsonSerializer.Serialize(multiFile, JsonDefaults.IndentedOptions));
            }
            else if (File.Exists(multiPath))
            {
                File.Delete(multiPath);
            }
            removedAnything = true;
        }

        if (string.Equals(packageId, AppConstants.PackageId, StringComparison.OrdinalIgnoreCase))
        {
            var legacyPath = Path.Combine(communityDir, AppConstants.LegacyStateFileName);
            if (File.Exists(legacyPath))
            {
                File.Delete(legacyPath);
                removedAnything = true;
            }
        }

        return removedAnything;
    }

    public static bool IsReparsePoint(string path) =>
        (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0;

    private static void SafeDeleteDirectory(string path)
    {
        if (!Directory.Exists(path)) return;
        try
        {
            Directory.Delete(path, recursive: true);
        }
        catch
        {
            // Ignore leftover cleanup errors
        }
    }
}
