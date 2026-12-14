using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Windows;
using SriLankaScenery.Core;
using WpfApp = System.Windows.Application;

namespace SriLankaScenery.App;

public partial class App : WpfApp
{
    private const int ATTACH_PARENT_PROCESS = -1;

    [DllImport("kernel32.dll")]
    private static extern bool AttachConsole(int dwProcessId);

    protected override async void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);

        var args = e.Args;
        if (args.Length == 0)
        {
            ShowMainWindow();
            return;
        }

        if (args.Contains("--version", StringComparer.OrdinalIgnoreCase))
        {
            AttachParentConsoleIfNeeded();
            Console.WriteLine($"SriLankaSceneryInstaller {AppConstants.AppVersion}");
            Shutdown(0);
            return;
        }

        var selfTestIdx = Array.FindIndex(args, a => a.Equals("--self-test", StringComparison.OrdinalIgnoreCase));
        if (selfTestIdx >= 0)
        {
            var outFile = selfTestIdx + 1 < args.Length ? args[selfTestIdx + 1] : "smoke.json";
            int code = RunSelfTest(outFile);
            Shutdown(code);
            return;
        }

        if (args.Contains("--boot-check", StringComparer.OrdinalIgnoreCase))
        {
            int code = await RunBootCheckAsync();
            Shutdown(code);
            return;
        }

        if (args.Contains("--check", StringComparer.OrdinalIgnoreCase))
        {
            AttachParentConsoleIfNeeded();
            bool asJson = args.Contains("--json", StringComparer.OrdinalIgnoreCase);
            int code = await RunCliCheckAsync(asJson);
            Shutdown(code);
            return;
        }

        if (args.Contains("--update", StringComparer.OrdinalIgnoreCase))
        {
            AttachParentConsoleIfNeeded();
            int code = await RunCliUpdateAsync();
            Shutdown(code);
            return;
        }

        if (args.Contains("--uninstall", StringComparer.OrdinalIgnoreCase))
        {
            AttachParentConsoleIfNeeded();
            int code = RunCliUninstall();
            Shutdown(code);
            return;
        }

        ShowMainWindow();
    }

    private void ShowMainWindow()
    {
        ShutdownMode = ShutdownMode.OnMainWindowClose;
        var win = new MainWindow();
        MainWindow = win;
        win.Show();
    }

    private static void AttachParentConsoleIfNeeded()
    {
        if (!Console.IsOutputRedirected)
        {
            AttachConsole(ATTACH_PARENT_PROCESS);
        }
    }

    private static int RunSelfTest(string outFile)
    {
        try
        {
            var detected = SimDetector.DetectInstalls();
            var payload = new
            {
                app = "SriLankaSceneryInstaller",
                version = AppConstants.AppVersion,
                runtime = ".NET " + Environment.Version,
                native_ui = "WPF",
                os = Environment.OSVersion.VersionString,
                start_on_boot_registered = WindowsIntegration.IsStartOnBootEnabled(),
                detected_sims = detected.Select(d => new
                {
                    sim = d.DisplayName,
                    distribution = d.Distribution,
                    community_dir = d.CommunityDir
                }).ToArray()
            };

            var fullOut = Path.GetFullPath(outFile);
            var dir = Path.GetDirectoryName(fullOut);
            if (!string.IsNullOrEmpty(dir))
            {
                Directory.CreateDirectory(dir);
            }
            File.WriteAllText(fullOut, JsonSerializer.Serialize(payload, JsonDefaults.IndentedOptions));
            return 0;
        }
        catch (Exception ex)
        {
            AttachParentConsoleIfNeeded();
            Console.Error.WriteLine($"Self-test failed: {ex.Message}");
            return 1;
        }
    }

    private static async Task<int> RunCliCheckAsync(bool asJson)
    {
        try
        {
            using var client = new CatalogClient();
            var catalog = await client.FetchCatalogAsync();
            var installs = SimDetector.DetectInstalls();
            var config = UserConfig.Load();
            var targets = installs.Select(i => i.CommunityDir).Concat(config.CustomDirs).Distinct(StringComparer.OrdinalIgnoreCase).ToList();

            var mergedInstalled = new Dictionary<string, InstalledAssetState>(StringComparer.OrdinalIgnoreCase);
            foreach (var dir in targets)
            {
                foreach (var kv in PackageInstaller.ReadInstalledAssetsState(dir))
                {
                    mergedInstalled[kv.Key] = kv.Value;
                }
            }

            if (asJson)
            {
                var doc = new
                {
                    version = AppConstants.AppVersion,
                    detected_targets = targets,
                    catalog_updated_at = catalog.CatalogUpdatedAt,
                    assets = catalog.Assets.Select(a =>
                    {
                        mergedInstalled.TryGetValue(a.Id, out var inst);
                        return new
                        {
                            a.Id,
                            a.Name,
                            remote_version = a.Version,
                            installed_version = inst?.Version,
                            a.SizeBytes,
                            a.SimCompatibility
                        };
                    })
                };
                Console.WriteLine(JsonSerializer.Serialize(doc, JsonDefaults.IndentedOptions));
            }
            else
            {
                Console.WriteLine($"Catalog updated: {catalog.CatalogUpdatedAt}");
                foreach (var a in catalog.Assets)
                {
                    mergedInstalled.TryGetValue(a.Id, out var inst);
                    Console.WriteLine($"- {a.Name} ({a.Id}): remote v{a.Version}, installed {(inst is null ? "none" : "v" + inst.Version)}");
                }
            }
            return 0;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"Check failed: {ex.Message}");
            return 1;
        }
    }

    private static async Task<int> RunCliUpdateAsync()
    {
        try
        {
            using var client = new CatalogClient();
            var catalog = await client.FetchCatalogAsync();
            var config = UserConfig.Load();
            var installs = SimDetector.DetectInstalls();
            var targets = installs.Select(i => i.CommunityDir).Concat(config.CustomDirs).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
            if (targets.Count == 0)
            {
                Console.Error.WriteLine("No MSFS Community folders found.");
                return 1;
            }

            var selectedIds = config.SelectedAssetIds.Count > 0
                ? new HashSet<string>(config.SelectedAssetIds, StringComparer.OrdinalIgnoreCase)
                : catalog.Assets.Where(a => a.DefaultSelected).Select(a => a.Id).ToHashSet(StringComparer.OrdinalIgnoreCase);

            var tempDir = Path.Combine(Path.GetTempPath(), $"lk-scenery-{Guid.NewGuid():N}");
            Directory.CreateDirectory(tempDir);
            try
            {
                foreach (var asset in catalog.Assets.Where(a => selectedIds.Contains(a.Id)))
                {
                    Console.WriteLine($"Downloading {asset.Name} v{asset.Version}...");
                    var zipFile = Path.Combine(tempDir, string.IsNullOrWhiteSpace(asset.AssetName) ? $"{asset.Id}.zip" : asset.AssetName);
                    var sha = await client.DownloadAndVerifyAssetAsync(asset.DownloadUrl, zipFile, asset.Sha256);
                    foreach (var dir in targets)
                    {
                        PackageInstaller.InstallFromArchive(zipFile, dir, asset, sha);
                        Console.WriteLine($"Installed {asset.Id} -> {dir}");
                    }
                }
            }
            finally
            {
                try { Directory.Delete(tempDir, true); } catch { }
            }

            return 0;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"Update failed: {ex.Message}");
            return 1;
        }
    }

    private static int RunCliUninstall()
    {
        var config = UserConfig.Load();
        var targets = SimDetector.DetectInstalls().Select(i => i.CommunityDir).Concat(config.CustomDirs).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
        int count = 0;
        foreach (var dir in targets)
        {
            if (PackageInstaller.UninstallPackage(dir, AppConstants.PackageId))
            {
                Console.WriteLine($"Removed from {dir}");
                count++;
            }
        }
        Console.WriteLine($"Done ({count} folder(s) updated).");
        return 0;
    }

    private static async Task<int> RunBootCheckAsync()
    {
        try
        {
            var config = UserConfig.Load();
            var targets = SimDetector.DetectInstalls()
                .Select(i => i.CommunityDir)
                .Concat(config.CustomDirs)
                .Where(d => Directory.Exists(d))
                .Distinct(StringComparer.OrdinalIgnoreCase)
                .ToList();

            if (targets.Count == 0)
            {
                return 0;
            }

            using var client = new CatalogClient();
            var catalog = await client.FetchCatalogAsync();

            var mergedInstalled = new Dictionary<string, InstalledAssetState>(StringComparer.OrdinalIgnoreCase);
            foreach (var dir in targets)
            {
                foreach (var kv in PackageInstaller.ReadInstalledAssetsState(dir))
                {
                    mergedInstalled[kv.Key] = kv.Value;
                }
            }

            var eval = PackageInstaller.EvaluateCatalogUpdates(catalog, mergedInstalled, config);
            if (!eval.HasNotifications)
            {
                return 0;
            }

            if (config.AutoInstallOnBoot && eval.UpdatedAssets.Count > 0)
            {
                var tempDir = Path.Combine(Path.GetTempPath(), $"lk-boot-{Guid.NewGuid():N}");
                Directory.CreateDirectory(tempDir);
                try
                {
                    foreach (var asset in eval.UpdatedAssets)
                    {
                        var zipPath = Path.Combine(tempDir, $"{asset.Id}.zip");
                        var sha = await client.DownloadAndVerifyAssetAsync(asset.DownloadUrl, zipPath, asset.Sha256);
                        foreach (var dir in targets)
                        {
                            PackageInstaller.InstallFromArchive(zipPath, dir, asset, sha);
                        }
                    }

                    WindowsIntegration.ShowBalloonNotification(
                        "Sri Lanka MSFS Scenery Updated",
                        $"Installed {eval.UpdatedAssets.Count} scenery update(s) automatically.");
                }
                finally
                {
                    try { Directory.Delete(tempDir, true); } catch { }
                }
            }
            else if (!string.Equals(eval.Signature, config.LastNotifiedSignature, StringComparison.Ordinal))
            {
                var parts = new List<string>();
                if (eval.UpdatedAssets.Count > 0)
                    parts.Add($"{eval.UpdatedAssets.Count} update(s)");
                if (eval.NewAssets.Count > 0)
                    parts.Add($"{eval.NewAssets.Count} new asset(s)");

                WindowsIntegration.ShowBalloonNotification(
                    "Sri Lanka MSFS Scenery",
                    $"Available: {string.Join(" and ", parts)}. Open Sri Lanka Scenery Updater to install.");

                config.LastNotifiedSignature = eval.Signature;
                config.Save();
            }

            foreach (var asset in catalog.Assets)
            {
                if (!config.KnownAssetIds.Contains(asset.Id, StringComparer.OrdinalIgnoreCase))
                {
                    config.KnownAssetIds.Add(asset.Id);
                }
            }
            config.Save();
            return 0;
        }
        catch
        {
            return 0;
        }
    }
}
