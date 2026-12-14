using System.ComponentModel;
using System.Runtime.CompilerServices;
using System.Windows.Media;
using SriLankaScenery.Core;
using WpfBrush = System.Windows.Media.Brush;
using WpfColor = System.Windows.Media.Color;

namespace SriLankaScenery.App;

public sealed class AssetViewModel : INotifyPropertyChanged
{
    private bool _isSelected;
    private string _statusText = "Available";
    private WpfBrush _statusBg = CreateBrush(0xE2, 0xE8, 0xF0);
    private WpfBrush _statusFg = CreateBrush(0x33, 0x41, 0x55);

    public AssetViewModel(CatalogAsset asset, bool isSelected)
    {
        Asset = asset;
        _isSelected = isSelected;
    }

    public CatalogAsset Asset { get; }

    public string Id => Asset.Id;
    public string Name => string.IsNullOrWhiteSpace(Asset.Name) ? Asset.Id : Asset.Name;
    public string Description => Asset.Description;
    public string MetaText
    {
        get
        {
            var sizeMb = Asset.SizeBytes / (1024.0 * 1024.0);
            var sims = Asset.SimCompatibility.Count > 0 ? string.Join(" / ", Asset.SimCompatibility) : "MSFS";
            var cells = Asset.Cells.Count > 0 ? $"  |  {Asset.Cells.Count} grid cell(s)" : "";
            return $"v{Asset.Version}  |  {sizeMb:0.0} MB  |  {sims}{cells}";
        }
    }

    public bool IsSelected
    {
        get => _isSelected;
        set
        {
            if (_isSelected != value)
            {
                _isSelected = value;
                OnPropertyChanged();
            }
        }
    }

    public string StatusText
    {
        get => _statusText;
        private set { _statusText = value; OnPropertyChanged(); }
    }

    public WpfBrush StatusBg
    {
        get => _statusBg;
        private set { _statusBg = value; OnPropertyChanged(); }
    }

    public WpfBrush StatusFg
    {
        get => _statusFg;
        private set { _statusFg = value; OnPropertyChanged(); }
    }

    public void UpdateStatus(AssetStatusKind status, string? installedVersion = null, bool isDark = false)
    {
        switch (status)
        {
            case AssetStatusKind.UpToDate:
                StatusText = installedVersion is not null ? $"Installed (v{installedVersion})" : "Up to date";
                StatusBg = isDark ? CreateBrush(0x14, 0x53, 0x2D) : CreateBrush(0xDC, 0xFC, 0xE7);
                StatusFg = isDark ? CreateBrush(0x86, 0xEF, 0xAC) : CreateBrush(0x16, 0x65, 0x34);
                break;

            case AssetStatusKind.UpdateAvailable:
                StatusText = $"Update: v{installedVersion} -> v{Asset.Version}";
                StatusBg = isDark ? CreateBrush(0x78, 0x35, 0x0F) : CreateBrush(0xFE, 0xF3, 0xC7);
                StatusFg = isDark ? CreateBrush(0xFC, 0xD3, 0x4D) : CreateBrush(0x92, 0x40, 0x0E);
                break;

            case AssetStatusKind.NewInCatalog:
                StatusText = "NEW in catalog";
                StatusBg = isDark ? CreateBrush(0x1E, 0x3A, 0x8A) : CreateBrush(0xDB, 0xEA, 0xFE);
                StatusFg = isDark ? CreateBrush(0x93, 0xC5, 0xFD) : CreateBrush(0x1D, 0x4E, 0xD8);
                break;

            default:
                StatusText = "Not installed";
                StatusBg = isDark ? CreateBrush(0x33, 0x41, 0x55) : CreateBrush(0xE2, 0xE8, 0xF0);
                StatusFg = isDark ? CreateBrush(0xCB, 0xD5, 0xE1) : CreateBrush(0x33, 0x41, 0x55);
                break;
        }
    }

    private static WpfBrush CreateBrush(byte r, byte g, byte b)
    {
        var brush = new SolidColorBrush(WpfColor.FromRgb(r, g, b));
        brush.Freeze();
        return brush;
    }

    public event PropertyChangedEventHandler? PropertyChanged;

    private void OnPropertyChanged([CallerMemberName] string? prop = null) =>
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(prop));
}

public sealed class TargetFolderViewModel : INotifyPropertyChanged
{
    private bool _isChecked = true;

    public TargetFolderViewModel(string label, string communityPath, bool isCustom, string badge)
    {
        Label = label;
        CommunityPath = communityPath;
        IsCustom = isCustom;
        Badge = badge;
    }

    public string Label { get; }
    public string CommunityPath { get; }
    public bool IsCustom { get; }
    public string Badge { get; }

    public bool IsChecked
    {
        get => _isChecked;
        set
        {
            if (_isChecked != value)
            {
                _isChecked = value;
                PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(nameof(IsChecked)));
            }
        }
    }

    public event PropertyChangedEventHandler? PropertyChanged;
}
