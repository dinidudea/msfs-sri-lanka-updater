using System.Diagnostics;
using System.IO.Compression;
using System.Net;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using SriLankaScenery.Core;
using Xunit;

namespace SriLankaScenery.Tests;

public sealed class UpdaterTests : IDisposable
{
    private readonly string _tempRoot;

    public UpdaterTests()
    {
        _tempRoot = Path.Combine(Path.GetTempPath(), $"sl-scenery-tests-{Guid.NewGuid():N}");
        Directory.CreateDirectory(_tempRoot);
    }

    public void Dispose()
    {
        try { Directory.Delete(_tempRoot, true); } catch { }
    }

    [Fact]
    public void ParseInstalledPackagesPath_ReadsQuotedPath()
    {
        var cfg = Path.Combine(_tempRoot, "UserCfg.opt");
        File.WriteAllText(cfg, """
            Version 66
            {Video
                Adapter "GPU"
            }
            InstalledPackagesPath "D:\MSFS\Packages"
            """);

        var parsed = SimDetector.ParseInstalledPackagesPath(cfg);
        Assert.Equal(Path.GetFullPath(@"D:\MSFS\Packages"), parsed);
    }

    [Fact]
    public void DetectInstalls_FindsBothMsfs2020AndMsfs2024()
    {
        var appData = Path.Combine(_tempRoot, "AppData");
        var localAppData = Path.Combine(_tempRoot, "LocalAppData");

        var cfg2020 = Path.Combine(appData, "Microsoft Flight Simulator", "UserCfg.opt");
        Directory.CreateDirectory(Path.GetDirectoryName(cfg2020)!);
        var pkg2020 = Path.Combine(_tempRoot, "MSFS2020");
        Directory.CreateDirectory(pkg2020);
        File.WriteAllText(cfg2020, $"InstalledPackagesPath \"{pkg2020}\"");

        var cfg2024 = Path.Combine(localAppData, "Packages", "Microsoft.Limitless_8wekyb3d8bbwe", "LocalCache", "UserCfg.opt");
        Directory.CreateDirectory(Path.GetDirectoryName(cfg2024)!);
        var pkg2024 = Path.Combine(_tempRoot, "MSFS2024");
        Directory.CreateDirectory(pkg2024);
        File.WriteAllText(cfg2024, $"InstalledPackagesPath \"{pkg2024}\"");

        var detected = SimDetector.DetectInstalls(appData, localAppData);
        Assert.Equal(2, detected.Count);
        Assert.Contains(detected, i => i.SimKey == "msfs2020" && i.CommunityDir == Path.Combine(pkg2020, "Community"));
        Assert.Contains(detected, i => i.SimKey == "msfs2024" && i.CommunityDir == Path.Combine(pkg2024, "Community"));
    }

    [Theory]
    [InlineData("0.2.0", "0.1.0", true)]
    [InlineData("v1.0.0", "v0", true)]
    [InlineData("v0", "v0", false)]
    [InlineData("0.1.0", "0.2.0", false)]
    [InlineData("v1", null, true)]
    public void VersionHelper_IsNewer_HandlesSemverAndTags(string? remote, string? installed, bool expected)
    {
        Assert.Equal(expected, VersionHelper.IsNewer(remote, installed));
    }

    [Fact]
    public void ExtractZipSafely_BlocksZipSlip()
    {
        var zipPath = Path.Combine(_tempRoot, "evil.zip");
        using (var fs = new FileStream(zipPath, FileMode.Create))
        using (var archive = new ZipArchive(fs, ZipArchiveMode.Create))
        {
            var entry = archive.CreateEntry("../../outside.txt");
            using var writer = new StreamWriter(entry.Open());
            writer.Write("malicious");
        }

        var dest = Path.Combine(_tempRoot, "extract");
        Assert.Throws<InvalidDataException>(() => PackageInstaller.ExtractZipSafely(zipPath, dest));
    }

    [Fact]
    public async Task DownloadAndVerifyAssetAsync_VerifiesSha256AndRejectsMismatch()
    {
        byte[] payload = Encoding.UTF8.GetBytes("sample msfs archive bytes");
        string expectedSha = Convert.ToHexString(SHA256.HashData(payload)).ToLowerInvariant();

        using var http = new HttpClient(new StubHandler(_ =>
            new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(payload) }));
        using var client = new CatalogClient(http);

        var okFile = Path.Combine(_tempRoot, "ok.zip");
        var actual = await client.DownloadAndVerifyAssetAsync("https://example.invalid/ok.zip", okFile, expectedSha);
        Assert.Equal(expectedSha, actual);
        Assert.True(File.Exists(okFile));

        var badFile = Path.Combine(_tempRoot, "bad.zip");
        await Assert.ThrowsAsync<InvalidDataException>(() =>
            client.DownloadAndVerifyAssetAsync("https://example.invalid/bad.zip", badFile, new string('0', 64)));
        Assert.False(File.Exists(badFile));
    }

    [Fact]
    public void InstallFromArchive_InstallsWritesBothStatesAndUpgradesCleanly()
    {
        var zipV0 = CreateSamplePackageZip("pkg-v0.zip", AppConstants.PackageId, "v0");
        var community = Path.Combine(_tempRoot, "Community");
        var assetV0 = new CatalogAsset
        {
            Id = AppConstants.PackageId,
            Name = "Sri Lanka Scenery",
            Version = "v0",
            Sha256 = "abc123",
            Cells = ["LK_R068_C135"]
        };

        PackageInstaller.InstallFromArchive(zipV0, community, assetV0, "abc123");

        Assert.True(File.Exists(Path.Combine(community, AppConstants.PackageId, "manifest.json")));
        Assert.True(File.Exists(Path.Combine(community, AppConstants.MultiAssetStateFileName)));
        Assert.True(File.Exists(Path.Combine(community, AppConstants.LegacyStateFileName)));

        var states = PackageInstaller.ReadInstalledAssetsState(community);
        Assert.Equal("v0", states[AppConstants.PackageId].Version);

        var zipV1 = CreateSamplePackageZip("pkg-v1.zip", AppConstants.PackageId, "v1");
        var assetV1 = new CatalogAsset
        {
            Id = AppConstants.PackageId,
            Name = "Sri Lanka Scenery",
            Version = "v1",
            Sha256 = "def456",
            Cells = ["LK_R068_C135", "LK_R068_C136"]
        };

        PackageInstaller.InstallFromArchive(zipV1, community, assetV1, "def456");

        var updatedStates = PackageInstaller.ReadInstalledAssetsState(community);
        Assert.Equal("v1", updatedStates[AppConstants.PackageId].Version);
        Assert.Equal(2, updatedStates[AppConstants.PackageId].ActiveCellsCount);
    }

    [Fact]
    public void UninstallPackage_RemovesJunctionWithoutDeletingTargetFiles()
    {
        var targetPackages = Path.Combine(_tempRoot, "DevPackages", AppConstants.PackageId);
        Directory.CreateDirectory(targetPackages);
        var sentinel = Path.Combine(targetPackages, "manifest.json");
        File.WriteAllText(sentinel, "{}");

        var community = Path.Combine(_tempRoot, "Community");
        Directory.CreateDirectory(community);
        var junction = Path.Combine(community, AppConstants.PackageId);

        var psi = new ProcessStartInfo("cmd.exe", $"/c mklink /J \"{junction}\" \"{targetPackages}\"")
        {
            CreateNoWindow = true,
            UseShellExecute = false
        };
        using var proc = Process.Start(psi)!;
        proc.WaitForExit();
        Assert.Equal(0, proc.ExitCode);
        Assert.True(PackageInstaller.IsReparsePoint(junction));

        bool removed = PackageInstaller.UninstallPackage(community, AppConstants.PackageId);
        Assert.True(removed);
        Assert.False(Directory.Exists(junction));
        Assert.True(File.Exists(sentinel));
    }

    [Fact]
    public void EvaluateCatalogUpdates_DetectsNewAndUpdatedAssets()
    {
        var catalog = new CatalogDocument
        {
            Assets =
            [
                new CatalogAsset { Id = AppConstants.PackageId, Version = "v1" },
                new CatalogAsset { Id = "dinidu-sigiriya", Version = "v0.1" }
            ]
        };
        var installed = new Dictionary<string, InstalledAssetState>
        {
            [AppConstants.PackageId] = new() { PackageId = AppConstants.PackageId, Version = "v0" }
        };
        var config = new UserConfig
        {
            SelectedAssetIds = [AppConstants.PackageId],
            KnownAssetIds = [AppConstants.PackageId]
        };

        var eval = PackageInstaller.EvaluateCatalogUpdates(catalog, installed, config);
        Assert.Single(eval.UpdatedAssets);
        Assert.Equal(AppConstants.PackageId, eval.UpdatedAssets[0].Id);
        Assert.Single(eval.NewAssets);
        Assert.Equal("dinidu-sigiriya", eval.NewAssets[0].Id);
        Assert.True(eval.HasNotifications);
    }

    [Fact]
    public void UserConfig_SaveAndLoad_RoundTripsCleanly()
    {
        var cfgPath = Path.Combine(_tempRoot, "cfg", "config.json");
        var cfg = new UserConfig
        {
            SelectedAssetIds = ["a", "b"],
            KnownAssetIds = ["a", "b"],
            CustomDirs = [@"E:\MSFSAddons\SriLanka"],
            AutoInstallOnBoot = true,
            LastNotifiedSignature = "sig"
        };
        cfg.Save(cfgPath);

        var loaded = UserConfig.Load(cfgPath);
        Assert.Equal(["a", "b"], loaded.SelectedAssetIds);
        Assert.Equal([@"E:\MSFSAddons\SriLanka"], loaded.CustomDirs);
        Assert.True(loaded.AutoInstallOnBoot);
        Assert.Equal("sig", loaded.LastNotifiedSignature);
    }

    private string CreateSamplePackageZip(string zipName, string packageId, string version)
    {
        var zipPath = Path.Combine(_tempRoot, zipName);
        using var fs = new FileStream(zipPath, FileMode.Create);
        using var archive = new ZipArchive(fs, ZipArchiveMode.Create);
        var manifest = archive.CreateEntry($"{packageId}/manifest.json");
        using var writer = new StreamWriter(manifest.Open());
        writer.Write(JsonSerializer.Serialize(new { title = packageId, package_version = version }));
        return zipPath;
    }

    private sealed class StubHandler(Func<HttpRequestMessage, HttpResponseMessage> responder) : HttpMessageHandler
    {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken) =>
            Task.FromResult(responder(request));
    }
}
