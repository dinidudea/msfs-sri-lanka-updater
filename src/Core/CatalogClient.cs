using System.Net;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text.Json;

namespace SriLankaScenery.Core;

public sealed class CatalogClient : IDisposable
{
    private readonly HttpClient _http;
    private readonly bool _ownsHttpClient;

    public CatalogClient(HttpClient? httpClient = null)
    {
        if (httpClient is not null)
        {
            _http = httpClient;
            _ownsHttpClient = false;
        }
        else
        {
            _http = new HttpClient { Timeout = TimeSpan.FromSeconds(45) };
            _http.DefaultRequestHeaders.UserAgent.Add(
                new ProductInfoHeaderValue("SriLankaSceneryInstaller", AppConstants.AppVersion));
            _ownsHttpClient = true;
        }
    }

    public async Task<CatalogDocument> FetchCatalogAsync(
        string? catalogUrl = null,
        string repo = AppConstants.SceneryRepo,
        CancellationToken ct = default)
    {
        var baseUrl = string.IsNullOrWhiteSpace(catalogUrl) ? AppConstants.DefaultCatalogUrl : catalogUrl;
        var sep = baseUrl.Contains('?') ? "&" : "?";
        var bustedUrl = $"{baseUrl}{sep}t={DateTimeOffset.UtcNow.ToUnixTimeSeconds()}";

        try
        {
            using var resp = await _http.GetAsync(bustedUrl, ct).ConfigureAwait(false);
            if (resp.StatusCode == HttpStatusCode.OK)
            {
                var json = await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
                var doc = JsonSerializer.Deserialize<CatalogDocument>(json, JsonDefaults.Options);
                if (doc is not null && doc.Assets.Count > 0)
                {
                    return doc;
                }
            }
        }
        catch (HttpRequestException)
        {
            // Fall through to legacy release-manifest lookup
        }
        catch (TaskCanceledException) when (!ct.IsCancellationRequested)
        {
            // Timeout -> try fallback
        }

        var fallback = await FetchLatestReleaseManifestAsync(repo, ct).ConfigureAwait(false);
        if (fallback is not null)
        {
            return new CatalogDocument
            {
                SchemaVersion = "1.0.0",
                CatalogUpdatedAt = fallback.ReleasedAt,
                SceneryRepo = repo,
                Assets =
                [
                    new CatalogAsset
                    {
                        Id = AppConstants.PackageId,
                        Name = "Sri Lanka Scenery (Complete Package)",
                        Category = "scenery-pack",
                        Description = string.IsNullOrWhiteSpace(fallback.Changelog)
                            ? "Sri Lanka custom scenery package for MSFS 2020 & MSFS 2024."
                            : fallback.Changelog,
                        SimCompatibility = fallback.SimCompatibility,
                        ReleaseTag = fallback.Version,
                        Version = fallback.Version,
                        AssetName = fallback.AssetName,
                        DownloadUrl = fallback.DownloadUrl,
                        Sha256 = fallback.Sha256,
                        SizeBytes = fallback.SizeBytes,
                        DefaultSelected = true
                    }
                ]
            };
        }

        throw new InvalidOperationException(
            $"Unable to fetch scenery catalog from {baseUrl} or GitHub Releases for {repo}.");
    }

    public async Task<ReleaseManifest?> FetchLatestReleaseManifestAsync(
        string repo = AppConstants.SceneryRepo,
        CancellationToken ct = default)
    {
        var apiLatest = $"https://api.github.com/repos/{repo}/releases/latest";
        using var req = new HttpRequestMessage(HttpMethod.Get, apiLatest);
        req.Headers.Accept.Add(new MediaTypeWithQualityHeaderValue("application/vnd.github+json"));

        using var resp = await _http.SendAsync(req, ct).ConfigureAwait(false);
        JsonElement releaseEl;
        if (resp.StatusCode == HttpStatusCode.OK)
        {
            using var doc = JsonDocument.Parse(await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false));
            releaseEl = doc.RootElement.Clone();
        }
        else
        {
            var apiList = $"https://api.github.com/repos/{repo}/releases";
            using var listReq = new HttpRequestMessage(HttpMethod.Get, apiList);
            listReq.Headers.Accept.Add(new MediaTypeWithQualityHeaderValue("application/vnd.github+json"));
            using var listResp = await _http.SendAsync(listReq, ct).ConfigureAwait(false);
            if (!listResp.IsSuccessStatusCode)
            {
                return null;
            }
            using var doc = JsonDocument.Parse(await listResp.Content.ReadAsStringAsync(ct).ConfigureAwait(false));
            if (doc.RootElement.ValueKind != JsonValueKind.Array || doc.RootElement.GetArrayLength() == 0)
            {
                return null;
            }
            releaseEl = doc.RootElement[0].Clone();
        }

        var tag = releaseEl.TryGetProperty("tag_name", out var tagProp) ? tagProp.GetString() ?? "" : "";
        var publishedAt = releaseEl.TryGetProperty("published_at", out var pubProp) ? pubProp.GetString() ?? "" : "";
        string? manifestUrl = null;
        string? zipUrl = null;
        string? zipName = null;
        long zipSize = 0;

        if (releaseEl.TryGetProperty("assets", out var assetsProp) && assetsProp.ValueKind == JsonValueKind.Array)
        {
            foreach (var item in assetsProp.EnumerateArray())
            {
                var name = item.TryGetProperty("name", out var n) ? n.GetString() ?? "" : "";
                var url = item.TryGetProperty("browser_download_url", out var u) ? u.GetString() ?? "" : "";
                var size = item.TryGetProperty("size", out var s) && s.TryGetInt64(out var sz) ? sz : 0L;

                if (string.Equals(name, "release-manifest.json", StringComparison.OrdinalIgnoreCase))
                {
                    manifestUrl = url;
                }
                else if (name.EndsWith(".zip", StringComparison.OrdinalIgnoreCase))
                {
                    zipUrl = url;
                    zipName = name;
                    zipSize = size;
                }
            }
        }

        if (!string.IsNullOrWhiteSpace(manifestUrl))
        {
            var manifestJson = await _http.GetStringAsync(manifestUrl, ct).ConfigureAwait(false);
            var parsed = JsonSerializer.Deserialize<ReleaseManifest>(manifestJson, JsonDefaults.Options);
            if (parsed is not null)
            {
                if (string.IsNullOrWhiteSpace(parsed.DownloadUrl) && !string.IsNullOrWhiteSpace(zipUrl))
                {
                    parsed.DownloadUrl = zipUrl;
                }
                if (string.IsNullOrWhiteSpace(parsed.Version))
                {
                    parsed.Version = tag;
                }
                return parsed;
            }
        }

        if (string.IsNullOrWhiteSpace(zipUrl))
        {
            return null;
        }

        return new ReleaseManifest
        {
            Version = tag,
            ReleasedAt = publishedAt,
            AssetName = zipName ?? "",
            DownloadUrl = zipUrl,
            SizeBytes = zipSize
        };
    }

    public async Task<string> DownloadAndVerifyAssetAsync(
        string downloadUrl,
        string destFilePath,
        string? expectedSha256 = null,
        IProgress<(long BytesReceived, long TotalBytes)>? progress = null,
        CancellationToken ct = default)
    {
        var dir = Path.GetDirectoryName(destFilePath);
        if (!string.IsNullOrEmpty(dir))
        {
            Directory.CreateDirectory(dir);
        }

        using var resp = await _http.GetAsync(downloadUrl, HttpCompletionOption.ResponseHeadersRead, ct).ConfigureAwait(false);
        resp.EnsureSuccessStatusCode();

        long totalBytes = resp.Content.Headers.ContentLength ?? -1L;
        await using var netStream = await resp.Content.ReadAsStreamAsync(ct).ConfigureAwait(false);
        await using var fileStream = new FileStream(destFilePath, FileMode.Create, FileAccess.Write, FileShare.None, 81920, useAsync: true);
        using var hasher = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);

        var buffer = new byte[81920];
        long received = 0;
        int read;
        while ((read = await netStream.ReadAsync(buffer, ct).ConfigureAwait(false)) > 0)
        {
            await fileStream.WriteAsync(buffer.AsMemory(0, read), ct).ConfigureAwait(false);
            hasher.AppendData(buffer, 0, read);
            received += read;
            progress?.Report((received, totalBytes));
        }

        var actualSha = Convert.ToHexString(hasher.GetHashAndReset()).ToLowerInvariant();
        if (!string.IsNullOrWhiteSpace(expectedSha256) &&
            !string.Equals(actualSha, expectedSha256.Trim(), StringComparison.OrdinalIgnoreCase))
        {
            fileStream.Close();
            try { File.Delete(destFilePath); } catch { }
            throw new InvalidDataException(
                $"SHA-256 checksum mismatch for download: expected {expectedSha256}, got {actualSha}.");
        }

        return actualSha;
    }

    public void Dispose()
    {
        if (_ownsHttpClient)
        {
            _http.Dispose();
        }
    }
}
