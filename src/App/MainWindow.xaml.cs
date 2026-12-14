using System.Collections.ObjectModel;
using System.IO;
using System.Windows;
using Microsoft.Win32;
using SriLankaScenery.Core;
using WpfMessageBox = System.Windows.MessageBox;

namespace SriLankaScenery.App;

public partial class MainWindow : Window
{
    private readonly ObservableCollection<TargetFolderViewModel> _targets = [];
    private readonly ObservableCollection<AssetViewModel> _assets = [];
    private readonly CatalogClient _client = new();
    private UserConfig _config = new();
    private CatalogDocument? _catalog;
    private bool _suppressCheckEvents;
    private bool _isBusy;

    public MainWindow()
    {
        Resources.Add("BoolToVis", new System.Windows.Controls.BooleanToVisibilityConverter());
        InitializeComponent();

        TargetsList.ItemsSource = _targets;
        AssetsList.ItemsSource = _assets;
        VersionBadge.Text = $"v{AppConstants.AppVersion}";

        SourceInitialized += OnSourceInitialized;
        Loaded += OnLoaded;
        Closed += (_, _) => _client.Dispose();
    }

    private void OnSourceInitialized(object? sender, EventArgs e)
    {
        ThemeHelper.ApplyWindowBackdrop(this);
        SystemEvents.UserPreferenceChanged += OnUserPreferenceChanged;
        Closed += (_, _) => SystemEvents.UserPreferenceChanged -= OnUserPreferenceChanged;
    }

    private void OnUserPreferenceChanged(object? sender, UserPreferenceChangedEventArgs e)
    {
        if (e.Category is UserPreferenceCategory.General or UserPreferenceCategory.Color)
        {
            Dispatcher.Invoke(() =>
            {
                ThemeHelper.ApplyWindowBackdrop(this);
                RefreshAssetStatuses();
            });
        }
    }

    private async void OnLoaded(object sender, RoutedEventArgs e)
    {
        _config = UserConfig.Load();

        _suppressCheckEvents = true;
        StartOnBootCheck.IsChecked = WindowsIntegration.IsStartOnBootEnabled();
        AutoInstallCheck.IsChecked = _config.AutoInstallOnBoot;
        _suppressCheckEvents = false;

        LoadTargets();
        await RefreshCatalogAsync();
    }

    private void LoadTargets()
    {
        _targets.Clear();
        var detected = SimDetector.DetectInstalls();
        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        foreach (var sim in detected)
        {
            seen.Add(sim.CommunityDir);
            _targets.Add(new TargetFolderViewModel(
                $"{sim.DisplayName} ({sim.Distribution})",
                sim.CommunityDir,
                isCustom: false,
                badge: sim.SimKey));
        }

        foreach (var custom in _config.CustomDirs)
        {
            var norm = Path.GetFullPath(custom);
            if (seen.Add(norm))
            {
                _targets.Add(new TargetFolderViewModel(
                    "Custom Folder",
                    norm,
                    isCustom: true,
                    badge: "custom"));
            }
        }

        NoSimsHint.Visibility = _targets.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
        AppendLog($"Detected {_targets.Count} target Community folder(s).");
    }

    private async Task RefreshCatalogAsync()
    {
        SetBusy(true, "Fetching latest scenery catalog from GitHub...");
        OpProgress.IsIndeterminate = true;
        try
        {
            _catalog = await _client.FetchCatalogAsync();
            _assets.Clear();

            var prevSelected = _config.SelectedAssetIds.ToHashSet(StringComparer.OrdinalIgnoreCase);
            bool hasPrevConfig = _config.SelectedAssetIds.Count > 0 || _config.KnownAssetIds.Count > 0;

            foreach (var asset in _catalog.Assets)
            {
                bool shouldCheck = hasPrevConfig
                    ? prevSelected.Contains(asset.Id) || (!_config.KnownAssetIds.Contains(asset.Id, StringComparer.OrdinalIgnoreCase) && asset.DefaultSelected)
                    : asset.DefaultSelected;

                var vm = new AssetViewModel(asset, shouldCheck);
                vm.PropertyChanged += (_, args) =>
                {
                    if (args.PropertyName == nameof(AssetViewModel.IsSelected) && !_suppressCheckEvents)
                    {
                        SaveSelections();
                    }
                };
                _assets.Add(vm);
            }

            foreach (var asset in _catalog.Assets)
            {
                if (!_config.KnownAssetIds.Contains(asset.Id, StringComparer.OrdinalIgnoreCase))
                {
                    _config.KnownAssetIds.Add(asset.Id);
                }
            }
            SaveSelections();

            RefreshAssetStatuses();
            var updatedText = string.IsNullOrWhiteSpace(_catalog.CatalogUpdatedAt)
                ? ""
                : $" (updated {_catalog.CatalogUpdatedAt})";
            StatusLine.Text = $"Loaded {_assets.Count} asset(s) from catalog{updatedText}.";
            AppendLog($"Catalog loaded: {_assets.Count} asset(s).");
        }
        catch (Exception ex)
        {
            StatusLine.Text = "Failed to fetch catalog.";
            AppendLog($"ERROR fetching catalog: {ex.Message}");
        }
        finally
        {
            OpProgress.IsIndeterminate = false;
            OpProgress.Value = 0;
            SetBusy(false);
        }
    }

    private void RefreshAssetStatuses()
    {
        var merged = new Dictionary<string, InstalledAssetState>(StringComparer.OrdinalIgnoreCase);
        foreach (var target in _targets)
        {
            foreach (var kv in PackageInstaller.ReadInstalledAssetsState(target.CommunityPath))
            {
                merged[kv.Key] = kv.Value;
            }
        }

        bool isDark = ThemeHelper.IsWindowsDarkMode();
        foreach (var vm in _assets)
        {
            merged.TryGetValue(vm.Id, out var inst);
            var status = PackageInstaller.GetAssetDisplayStatus(vm.Asset, merged, _config);
            vm.UpdateStatus(status, inst?.Version, isDark);
        }
    }

    private void SaveSelections()
    {
        _config.SelectedAssetIds = _assets.Where(a => a.IsSelected).Select(a => a.Id).ToList();
        _config.Save();
    }

    private void AddCustomFolder_Click(object sender, RoutedEventArgs e)
    {
        var dlg = new OpenFolderDialog
        {
            Title = "Select MSFS Community Folder (or Addons Linker Folder)",
            Multiselect = false
        };
        if (dlg.ShowDialog(this) == true && !string.IsNullOrWhiteSpace(dlg.FolderName))
        {
            var normalized = Path.GetFullPath(dlg.FolderName);
            if (!_config.CustomDirs.Contains(normalized, StringComparer.OrdinalIgnoreCase))
            {
                _config.CustomDirs.Add(normalized);
                _config.Save();
            }
            LoadTargets();
            RefreshAssetStatuses();
        }
    }

    private void RemoveCustomFolder_Click(object sender, RoutedEventArgs e)
    {
        if (sender is System.Windows.Controls.Button { Tag: string path })
        {
            _config.CustomDirs.RemoveAll(p => string.Equals(p, path, StringComparison.OrdinalIgnoreCase));
            _config.Save();
            LoadTargets();
            RefreshAssetStatuses();
        }
    }

    private async void RefreshCatalog_Click(object sender, RoutedEventArgs e)
    {
        if (!_isBusy)
        {
            await RefreshCatalogAsync();
        }
    }

    private void TickAll_Click(object sender, RoutedEventArgs e)
    {
        _suppressCheckEvents = true;
        foreach (var a in _assets) a.IsSelected = true;
        _suppressCheckEvents = false;
        SaveSelections();
    }

    private void UntickAll_Click(object sender, RoutedEventArgs e)
    {
        _suppressCheckEvents = true;
        foreach (var a in _assets) a.IsSelected = false;
        _suppressCheckEvents = false;
        SaveSelections();
    }

    private void StartOnBoot_Changed(object sender, RoutedEventArgs e)
    {
        if (_suppressCheckEvents) return;
        bool enable = StartOnBootCheck.IsChecked == true;
        try
        {
            if (enable)
            {
                WindowsIntegration.InstallToLocalAppDataAndStartMenu();
            }
            WindowsIntegration.SetStartOnBoot(enable);
            AppendLog(enable
                ? "Registered Start-on-Boot in HKCU Run key (no admin required)."
                : "Removed Start-on-Boot entry from HKCU Run key.");
        }
        catch (Exception ex)
        {
            AppendLog($"ERROR updating Start-on-Boot: {ex.Message}");
            WpfMessageBox.Show(this, ex.Message, AppConstants.AppTitle, MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }

    private void AutoInstall_Changed(object sender, RoutedEventArgs e)
    {
        if (_suppressCheckEvents) return;
        _config.AutoInstallOnBoot = AutoInstallCheck.IsChecked == true;
        _config.Save();
        AppendLog($"Auto-install updates at boot: {(_config.AutoInstallOnBoot ? "Enabled" : "Disabled")}.");
    }

    private void InstallStartMenu_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            var lnk = WindowsIntegration.InstallToLocalAppDataAndStartMenu();
            AppendLog($"Installed to Start Menu: {lnk}");
            StatusLine.Text = "Installed shortcut to Windows Start Menu.";
            WpfMessageBox.Show(
                this,
                $"Installed launcher to:\n{AppConstants.InstalledExePath}\n\nStart Menu shortcut:\n{lnk}",
                AppConstants.AppTitle,
                MessageBoxButton.OK,
                MessageBoxImage.Information);
        }
        catch (Exception ex)
        {
            AppendLog($"ERROR installing to Start Menu: {ex.Message}");
            WpfMessageBox.Show(this, ex.Message, AppConstants.AppTitle, MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }

    private async void InstallTicked_Click(object sender, RoutedEventArgs e)
    {
        var activeTargets = _targets.Where(t => t.IsChecked).Select(t => t.CommunityPath).ToList();
        if (activeTargets.Count == 0)
        {
            WpfMessageBox.Show(this, "Please select at least one target Community folder.", AppConstants.AppTitle, MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }

        var selectedAssets = _assets.Where(a => a.IsSelected).Select(a => a.Asset).ToList();
        if (selectedAssets.Count == 0)
        {
            WpfMessageBox.Show(this, "Please tick at least one scenery asset to install or update.", AppConstants.AppTitle, MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }

        SaveSelections();
        SetBusy(true, $"Installing {selectedAssets.Count} asset(s)...");
        OpProgress.IsIndeterminate = false;
        OpProgress.Value = 0;

        var tempDir = Path.Combine(Path.GetTempPath(), $"lk-install-{Guid.NewGuid():N}");
        Directory.CreateDirectory(tempDir);

        try
        {
            int idx = 0;
            foreach (var asset in selectedAssets)
            {
                idx++;
                StatusLine.Text = $"Downloading {asset.Name} v{asset.Version} ({idx}/{selectedAssets.Count})...";
                AppendLog($"Downloading {asset.Name} v{asset.Version} from {asset.DownloadUrl}");

                var fileName = string.IsNullOrWhiteSpace(asset.AssetName) ? $"{asset.Id}.zip" : asset.AssetName;
                var zipPath = Path.Combine(tempDir, fileName);

                var progress = new Progress<(long Received, long Total)>(p =>
                {
                    if (p.Total > 0)
                    {
                        OpProgress.Value = Math.Clamp(p.Received * 100.0 / p.Total, 0, 100);
                    }
                });

                var actualSha = await _client.DownloadAndVerifyAssetAsync(asset.DownloadUrl, zipPath, asset.Sha256, progress);
                AppendLog($"Verified SHA-256: {actualSha}");

                foreach (var dir in activeTargets)
                {
                    StatusLine.Text = $"Installing {asset.Id} into {dir}...";
                    await Task.Run(() => PackageInstaller.InstallFromArchive(zipPath, dir, asset, actualSha));
                    AppendLog($"Installed {asset.Id} v{asset.Version} -> {dir}");
                }
            }

            OpProgress.Value = 100;
            RefreshAssetStatuses();
            StatusLine.Text = $"Successfully installed/updated {selectedAssets.Count} pack(s).";
            WindowsIntegration.ShowBalloonNotification(
                "Sri Lanka Scenery Installed",
                $"Installed {selectedAssets.Count} scenery pack(s) to {activeTargets.Count} simulator folder(s).");
        }
        catch (Exception ex)
        {
            AppendLog($"ERROR: {ex.Message}");
            StatusLine.Text = "Installation failed. See activity log.";
            WpfMessageBox.Show(this, ex.Message, AppConstants.AppTitle, MessageBoxButton.OK, MessageBoxImage.Error);
        }
        finally
        {
            try { Directory.Delete(tempDir, true); } catch { }
            SetBusy(false);
        }
    }

    private void UninstallSelected_Click(object sender, RoutedEventArgs e)
    {
        var activeTargets = _targets.Where(t => t.IsChecked).Select(t => t.CommunityPath).ToList();
        var selectedAssets = _assets.Where(a => a.IsSelected).Select(a => a.Asset).ToList();
        if (activeTargets.Count == 0 || selectedAssets.Count == 0)
        {
            WpfMessageBox.Show(this, "Tick at least one asset and one target folder to uninstall.", AppConstants.AppTitle, MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }

        var confirm = WpfMessageBox.Show(
            this,
            $"Remove {selectedAssets.Count} ticked scenery pack(s) from {activeTargets.Count} selected folder(s)?",
            AppConstants.AppTitle,
            MessageBoxButton.YesNo,
            MessageBoxImage.Question);

        if (confirm != MessageBoxResult.Yes) return;

        int removed = 0;
        foreach (var dir in activeTargets)
        {
            foreach (var asset in selectedAssets)
            {
                if (PackageInstaller.UninstallPackage(dir, asset.Id))
                {
                    AppendLog($"Removed {asset.Id} from {dir}");
                    removed++;
                }
            }
        }

        RefreshAssetStatuses();
        StatusLine.Text = $"Removed {removed} package installation(s).";
    }

    private void SetBusy(bool busy, string? status = null)
    {
        _isBusy = busy;
        InstallBtn.IsEnabled = !busy;
        UninstallBtn.IsEnabled = !busy;
        RefreshBtn.IsEnabled = !busy;
        TickAllBtn.IsEnabled = !busy;
        UntickAllBtn.IsEnabled = !busy;
        if (!string.IsNullOrEmpty(status))
        {
            StatusLine.Text = status;
        }
    }

    private void AppendLog(string message)
    {
        var line = $"[{DateTime.Now:HH:mm:ss}] {message}{Environment.NewLine}";
        LogBox.AppendText(line);
        LogBox.ScrollToEnd();
    }
}
