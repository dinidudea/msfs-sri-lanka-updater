using System.Text.Json;
using System.Text.Json.Serialization;

namespace SriLankaScenery.Core;

public sealed class CatalogDocument
{
    [JsonPropertyName("schema_version")]
    public string SchemaVersion { get; set; } = "1.0.0";

    [JsonPropertyName("catalog_updated_at")]
    public string CatalogUpdatedAt { get; set; } = "";

    [JsonPropertyName("scenery_repo")]
    public string SceneryRepo { get; set; } = AppConstants.SceneryRepo;

    [JsonPropertyName("assets")]
    public List<CatalogAsset> Assets { get; set; } = [];
}

public sealed class CatalogAsset
{
    [JsonPropertyName("id")]
    public string Id { get; set; } = "";

    [JsonPropertyName("name")]
    public string Name { get; set; } = "";

    [JsonPropertyName("category")]
    public string Category { get; set; } = "scenery";

    [JsonPropertyName("description")]
    public string Description { get; set; } = "";

    [JsonPropertyName("cells")]
    public List<string> Cells { get; set; } = [];

    [JsonPropertyName("locations")]
    public List<string> Locations { get; set; } = [];

    [JsonPropertyName("sim_compatibility")]
    public List<string> SimCompatibility { get; set; } = ["MSFS 2020", "MSFS 2024"];

    [JsonPropertyName("release_tag")]
    public string ReleaseTag { get; set; } = "";

    [JsonPropertyName("version")]
    public string Version { get; set; } = "";

    [JsonPropertyName("asset_name")]
    public string AssetName { get; set; } = "";

    [JsonPropertyName("download_url")]
    public string DownloadUrl { get; set; } = "";

    [JsonPropertyName("sha256")]
    public string Sha256 { get; set; } = "";

    [JsonPropertyName("size_bytes")]
    public long SizeBytes { get; set; }

    [JsonPropertyName("default_selected")]
    public bool DefaultSelected { get; set; } = true;
}

public sealed class ReleaseManifest
{
    [JsonPropertyName("version")]
    public string Version { get; set; } = "";

    [JsonPropertyName("released_at")]
    public string ReleasedAt { get; set; } = "";

    [JsonPropertyName("asset_name")]
    public string AssetName { get; set; } = "";

    [JsonPropertyName("download_url")]
    public string DownloadUrl { get; set; } = "";

    [JsonPropertyName("sha256")]
    public string Sha256 { get; set; } = "";

    [JsonPropertyName("size_bytes")]
    public long SizeBytes { get; set; }

    [JsonPropertyName("active_cells_count")]
    public int ActiveCellsCount { get; set; }

    [JsonPropertyName("sim_compatibility")]
    public List<string> SimCompatibility { get; set; } = ["MSFS 2020", "MSFS 2024"];

    [JsonPropertyName("changelog")]
    public string Changelog { get; set; } = "";
}

public sealed class InstalledAssetState
{
    [JsonPropertyName("package_id")]
    public string PackageId { get; set; } = "";

    [JsonPropertyName("version")]
    public string Version { get; set; } = "";

    [JsonPropertyName("sha256")]
    public string Sha256 { get; set; } = "";

    [JsonPropertyName("active_cells_count")]
    public int ActiveCellsCount { get; set; }

    [JsonPropertyName("installed_at")]
    public string InstalledAt { get; set; } = "";
}

public sealed class MultiAssetStateFile
{
    [JsonPropertyName("schema_version")]
    public string SchemaVersion { get; set; } = "1.0.0";

    [JsonPropertyName("assets")]
    public Dictionary<string, InstalledAssetState> Assets { get; set; } = new(StringComparer.OrdinalIgnoreCase);
}

public sealed class UserConfig
{
    [JsonPropertyName("selected_asset_ids")]
    public List<string> SelectedAssetIds { get; set; } = [];

    [JsonPropertyName("known_asset_ids")]
    public List<string> KnownAssetIds { get; set; } = [];

    [JsonPropertyName("custom_dirs")]
    public List<string> CustomDirs { get; set; } = [];

    [JsonPropertyName("auto_install_on_boot")]
    public bool AutoInstallOnBoot { get; set; }

    [JsonPropertyName("last_notified_signature")]
    public string LastNotifiedSignature { get; set; } = "";

    public static UserConfig Load(string? configPath = null)
    {
        var path = configPath ?? AppConstants.ConfigFilePath;
        if (!File.Exists(path))
        {
            return new UserConfig();
        }
        try
        {
            var json = File.ReadAllText(path);
            return JsonSerializer.Deserialize<UserConfig>(json, JsonDefaults.Options) ?? new UserConfig();
        }
        catch
        {
            return new UserConfig();
        }
    }

    public void Save(string? configPath = null)
    {
        var path = configPath ?? AppConstants.ConfigFilePath;
        var dir = Path.GetDirectoryName(path);
        if (!string.IsNullOrEmpty(dir))
        {
            Directory.CreateDirectory(dir);
        }
        var json = JsonSerializer.Serialize(this, JsonDefaults.IndentedOptions);
        File.WriteAllText(path, json);
    }
}

public sealed record SimInstall(
    string SimKey,
    string DisplayName,
    string Distribution,
    string PackagesRoot,
    string CommunityDir,
    string SourceCfgPath);

public enum AssetStatusKind
{
    UpToDate,
    UpdateAvailable,
    NewInCatalog,
    Available
}

public sealed record CatalogEvaluation(
    List<CatalogAsset> NewAssets,
    List<CatalogAsset> UpdatedAssets,
    List<CatalogAsset> UpToDateAssets,
    List<CatalogAsset> AvailableNotSelected)
{
    public bool HasNotifications => NewAssets.Count > 0 || UpdatedAssets.Count > 0;

    public string Signature
    {
        get
        {
            var newPart = string.Join(",", NewAssets.Select(a => $"{a.Id}:{a.Version}"));
            var updPart = string.Join(",", UpdatedAssets.Select(a => $"{a.Id}:{a.Version}"));
            return $"{newPart}|{updPart}";
        }
    }
}

public static class JsonDefaults
{
    public static readonly JsonSerializerOptions Options = new()
    {
        PropertyNameCaseInsensitive = true,
        ReadCommentHandling = JsonCommentHandling.Skip,
        AllowTrailingCommas = true
    };

    public static readonly JsonSerializerOptions IndentedOptions = new()
    {
        PropertyNameCaseInsensitive = true,
        WriteIndented = true
    };
}
