using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Pipes;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;

namespace JoyboyRoutine;

public class SimpleCheckItem
{
    public string Id { get; set; } = Guid.NewGuid().ToString("N");
    public string FromTime { get; set; } = "";
    public string ToTime { get; set; } = "";
    public string Title { get; set; } = "";
    public bool Done { get; set; }
    public bool Fixed { get; set; }
}

public class CustomProgramme
{
    public string Id { get; set; } = Guid.NewGuid().ToString("N");
    public string Name { get; set; } = "برنامجي اليومي";
    public List<SimpleCheckItem> Items { get; set; } = new();
}

public class SimpleNoteItem
{
    public string Id { get; set; } = Guid.NewGuid().ToString("N");
    public string Text { get; set; } = "";
}

public class CustomRoutineState
{
    public string Lang { get; set; } = "ar"; // ar, fr, en
    public string ActiveProgrammeId { get; set; } = "prog_1";
    public List<CustomProgramme> Programmes { get; set; } = new();
    public List<SimpleCheckItem> Tasks { get; set; } = new();
    public List<SimpleCheckItem> Salat { get; set; } = new();
    public List<SimpleCheckItem> Kraya { get; set; } = new();
    public List<SimpleNoteItem> Notes { get; set; } = new();
}

public sealed class DiscordRichPresence : IDisposable
{
    private const string ClientId = "1490788740002480342";
    private NamedPipeClientStream? _pipe;
    private readonly long _startTimestamp = DateTimeOffset.UtcNow.ToUnixTimeSeconds();
    private string _avatarUrl = "https://cdn.discordapp.com/avatars/917442222838911019/a_d19b6f7c00ddba5e97598e30654a5973.gif";
    private string _lastDetails = "Daily Routine Manager";
    private string _lastState = "Organizing my day";
    private bool _disposed;
    private readonly Action<bool, string> _onStatusChanged;

    public DiscordRichPresence(Action<bool, string> onStatusChanged)
    {
        _onStatusChanged = onStatusChanged;
        _ = Task.Run(BackgroundLoopAsync);
    }

    public void Update(string details, string state)
    {
        _lastDetails = details;
        _lastState = state;
        _ = Task.Run(SendSetActivityAsync);
    }

    private async Task BackgroundLoopAsync()
    {
        while (!_disposed)
        {
            try
            {
                if (_pipe == null || !_pipe.IsConnected)
                {
                    await ConnectAndHandshakeAsync();
                }
                await SendSetActivityAsync();
            }
            catch
            {
                _onStatusChanged(false, "");
                try { _pipe?.Dispose(); } catch { }
                _pipe = null;
            }
            await Task.Delay(12000);
        }
    }

    private async Task ConnectAndHandshakeAsync()
    {
        for (int i = 0; i <= 9; i++)
        {
            var candidate = new NamedPipeClientStream(".", $"discord-ipc-{i}", PipeDirection.InOut, PipeOptions.Asynchronous);
            try
            {
                await candidate.ConnectAsync(800);
                _pipe = candidate;
                break;
            }
            catch
            {
                candidate.Dispose();
            }
        }

        if (_pipe == null || !_pipe.IsConnected)
        {
            _onStatusChanged(false, "");
            return;
        }

        var hsJson = JsonSerializer.Serialize(new { v = 1, client_id = ClientId });
        await WriteFrameAsync(0, hsJson);

        var (_, respJson) = await ReadFrameAsync();
        string username = "";
        try
        {
            using var doc = JsonDocument.Parse(respJson);
            if (doc.RootElement.TryGetProperty("data", out var data) &&
                data.TryGetProperty("user", out var user))
            {
                if (user.TryGetProperty("username", out var un))
                    username = un.GetString() ?? "";
                if (user.TryGetProperty("id", out var uid) && user.TryGetProperty("avatar", out var av))
                {
                    var idStr = uid.GetString();
                    var avStr = av.GetString();
                    if (!string.IsNullOrEmpty(idStr) && !string.IsNullOrEmpty(avStr))
                    {
                        var ext = avStr.StartsWith("a_") ? "gif" : "png";
                        _avatarUrl = $"https://cdn.discordapp.com/avatars/{idStr}/{avStr}.{ext}";
                    }
                }
            }
        }
        catch { }

        _onStatusChanged(true, username);
    }

    private async Task SendSetActivityAsync()
    {
        if (_pipe == null || !_pipe.IsConnected) return;

        var payload = new
        {
            cmd = "SET_ACTIVITY",
            args = new
            {
                pid = Environment.ProcessId,
                activity = new
                {
                    name = "Daily Routine Manager",
                    details = _lastDetails,
                    state = _lastState,
                    timestamps = new { start = _startTimestamp },
                    assets = new
                    {
                        large_image = _avatarUrl,
                        large_text = "Daily Routine Manager"
                    }
                }
            },
            nonce = Guid.NewGuid().ToString("N")
        };

        var json = JsonSerializer.Serialize(payload);
        await WriteFrameAsync(1, json);
        _ = await ReadFrameAsync();
    }

    private async Task WriteFrameAsync(int opcode, string json)
    {
        if (_pipe == null) return;
        var bytes = Encoding.UTF8.GetBytes(json);
        var header = new byte[8];
        BitConverter.GetBytes(opcode).CopyTo(header, 0);
        BitConverter.GetBytes(bytes.Length).CopyTo(header, 4);
        await _pipe.WriteAsync(header, 0, 8);
        await _pipe.WriteAsync(bytes, 0, bytes.Length);
        await _pipe.FlushAsync();
    }

    private async Task<(int Opcode, string Json)> ReadFrameAsync()
    {
        if (_pipe == null) return (-1, "{}");
        var header = new byte[8];
        int read = 0;
        while (read < 8)
        {
            int r = await _pipe.ReadAsync(header, read, 8 - read);
            if (r <= 0) throw new EndOfStreamException();
            read += r;
        }
        int op = BitConverter.ToInt32(header, 0);
        int len = BitConverter.ToInt32(header, 4);
        var buf = new byte[len];
        int got = 0;
        while (got < len)
        {
            int r = await _pipe.ReadAsync(buf, got, len - got);
            if (r <= 0) throw new EndOfStreamException();
            got += r;
        }
        return (op, Encoding.UTF8.GetString(buf));
    }

    public void Dispose()
    {
        _disposed = true;
        try { _pipe?.Dispose(); } catch { }
    }
}

public partial class MainWindow : Window
{
    private CustomRoutineState _state = new();
    private string _currentTab = "programmes";
    private string? _editingItemId;
    private bool _discordConnected;
    private string _discordUser = "";
    private readonly string _saveFile;
    private readonly DiscordRichPresence _discord;

    public MainWindow()
    {
        InitializeComponent();

        var dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "JoyboyRoutine");
        Directory.CreateDirectory(dir);
        _saveFile = Path.Combine(dir, "routine_3lang_v3.json");

        LoadState();

        _discord = new DiscordRichPresence((connected, username) =>
        {
            _discordConnected = connected;
            _discordUser = username;
            Dispatcher.InvokeAsync(UpdateDiscordBadgeUi);
        });

        Closed += (_, _) => _discord.Dispose();

        ApplyLanguageAndRender();
    }

    private string Tr(string ar, string fr, string en) => _state.Lang switch
    {
        "fr" => fr,
        "en" => en,
        _    => ar
    };

    private string PrayerName(string id) => id switch
    {
        "fajr"    => Tr("صلاة الفجر",   "Fajr",    "Fajr"),
        "dhuhr"   => Tr("صلاة الظهر",   "Dhuhr",   "Dhuhr"),
        "asr"     => Tr("صلاة العصر",   "Asr",     "Asr"),
        "maghrib" => Tr("صلاة المغرب",  "Maghrib", "Maghrib"),
        "isha"    => Tr("صلاة العشاء",  "Isha",    "Isha"),
        _         => id
    };

    private void LoadState()
    {
        try
        {
            if (File.Exists(_saveFile))
            {
                var loaded = JsonSerializer.Deserialize<CustomRoutineState>(File.ReadAllText(_saveFile));
                if (loaded != null && loaded.Salat.Count >= 5)
                {
                    if (loaded.Programmes.Count == 0)
                    {
                        loaded.Programmes.Add(new CustomProgramme { Id = "prog_1", Name = "برنامجي اليومي" });
                        loaded.ActiveProgrammeId = "prog_1";
                    }
                    _state = loaded;
                    return;
                }
            }
        }
        catch { }

        _state = new CustomRoutineState
        {
            Lang = "ar",
            ActiveProgrammeId = "prog_1",
            Programmes = new List<CustomProgramme>
            {
                new() { Id = "prog_1", Name = "برنامجي اليومي" }
            },
            Salat = new List<SimpleCheckItem>
            {
                new() { Id = "fajr",    Fixed = true },
                new() { Id = "dhuhr",   Fixed = true },
                new() { Id = "asr",     Fixed = true },
                new() { Id = "maghrib", Fixed = true },
                new() { Id = "isha",    Fixed = true }
            }
        };
        SaveState();
    }

    private CustomProgramme GetActiveProgramme()
    {
        var p = _state.Programmes.FirstOrDefault(x => x.Id == _state.ActiveProgrammeId);
        if (p == null)
        {
            p = _state.Programmes[0];
            _state.ActiveProgrammeId = p.Id;
        }
        return p;
    }

    private void SaveState()
    {
        try
        {
            File.WriteAllText(_saveFile, JsonSerializer.Serialize(_state, new JsonSerializerOptions { WriteIndented = true }));
        }
        catch { }
        SyncDiscordPresence();
    }

    private void UpdateDiscordBadgeUi()
    {
        if (_discordConnected)
        {
            string suffix = string.IsNullOrEmpty(_discordUser) ? "" : $" ({_discordUser})";
            DiscordStatusText.Text = Tr($"Discord: متصل{suffix}", $"Discord : Connecté{suffix}", $"Discord: Connected{suffix}");
            DiscordBadge.Background = new SolidColorBrush(Color.FromRgb(240, 253, 244));
            DiscordBadge.BorderBrush = new SolidColorBrush(Color.FromRgb(187, 247, 208));
            DiscordStatusText.Foreground = new SolidColorBrush(Color.FromRgb(21, 128, 61));
        }
        else
        {
            DiscordStatusText.Text = Tr("Discord: غير متصل", "Discord : Hors ligne", "Discord: Offline");
            DiscordBadge.Background = new SolidColorBrush(Color.FromRgb(243, 244, 246));
            DiscordBadge.BorderBrush = new SolidColorBrush(Color.FromRgb(229, 231, 235));
            DiscordStatusText.Foreground = new SolidColorBrush(Color.FromRgb(107, 114, 128));
        }
    }

    private void SyncDiscordPresence()
    {
        var prog = GetActiveProgramme();
        string details = _currentTab switch
        {
            "programmes" => Tr($"برنامج: {prog.Name}", $"Programme : {prog.Name}", $"Program: {prog.Name}"),
            "tasks"      => Tr("في قسم: المهام",       "Section : Tâches",       "Section: Tasks"),
            "salat"      => Tr("في قسم: الصلاة",       "Section : Prière",       "Section: Prayer"),
            "kraya"      => Tr("في قسم: القراية",      "Section : Études",       "Section: Study"),
            "notes"      => Tr("في قسم: الملاحظات",    "Section : Notes",        "Section: Notes"),
            _            => "Daily Routine Manager"
        };

        int salatDone = _state.Salat.Take(5).Count(x => x.Done);
        int progDone = prog.Items.Count(x => x.Done);
        string statusLine = Tr(
            $"الصلاة: {salatDone}/5 • البرنامج: {progDone}/{prog.Items.Count}",
            $"Prière : {salatDone}/5 • Programme : {progDone}/{prog.Items.Count}",
            $"Prayer: {salatDone}/5 • Program: {progDone}/{prog.Items.Count}"
        );
        _discord?.Update(details, statusLine);
    }

    private void ApplyLanguageAndRender()
    {
        bool isRtl = _state.Lang == "ar";
        var dir = isRtl ? FlowDirection.RightToLeft : FlowDirection.LeftToRight;
        TabsBarPanel.FlowDirection = dir;
        TabsBarPanel.HorizontalAlignment = isRtl ? HorizontalAlignment.Right : HorizontalAlignment.Left;
        ContentArea.FlowDirection = dir;

        LangArBtn.Style = (Style)FindResource(_state.Lang == "ar" ? "DarkBtn" : "LightBtn");
        LangFrBtn.Style = (Style)FindResource(_state.Lang == "fr" ? "DarkBtn" : "LightBtn");
        LangEnBtn.Style = (Style)FindResource(_state.Lang == "en" ? "DarkBtn" : "LightBtn");

        ResetDayBtn.Content = Tr("يوم جديد", "Nouveau jour", "New Day");
        TabProgrammes.Content = Tr("برامجي", "Programmes", "Programs");
        TabTasks.Content      = Tr("المهام", "Tâches", "Tasks");
        TabSalat.Content      = Tr("الصلاة", "Prière", "Prayer");
        TabKraya.Content      = Tr("القراية", "Études", "Study");
        TabNotes.Content      = Tr("الملاحظات", "Notes", "Notes");

        var tabMap = new Dictionary<string, Button>
        {
            ["programmes"] = TabProgrammes,
            ["tasks"]      = TabTasks,
            ["salat"]      = TabSalat,
            ["kraya"]      = TabKraya,
            ["notes"]      = TabNotes
        };
        foreach (var kv in tabMap)
            kv.Value.Style = (Style)FindResource(kv.Key == _currentTab ? "DarkBtn" : "LightBtn");

        UpdateDiscordBadgeUi();
        Render();
        SyncDiscordPresence();
    }

    private void SelectTab(string tab)
    {
        _currentTab = tab;
        _editingItemId = null;
        ApplyLanguageAndRender();
    }

    private void Render()
    {
        ContentArea.Children.Clear();

        /* ==================== 1. PROGRAMMES ==================== */
        if (_currentTab == "programmes")
        {
            var prog = GetActiveProgramme();
            ContentArea.Children.Add(MakeTitle(Tr("اصنع برنامجك وحدك", "Créer mon programme", "Build Your Program")));

            var progBox = new Border
            {
                Background = new SolidColorBrush(Color.FromRgb(249, 250, 251)),
                BorderBrush = (Brush)FindResource("BorderGray"),
                BorderThickness = new Thickness(1),
                CornerRadius = new CornerRadius(10),
                Padding = new Thickness(12),
                Margin = new Thickness(0, 0, 0, 16)
            };
            var progBoxStack = new StackPanel();

            var newProgGrid = new Grid { Margin = new Thickness(0, 0, 0, 10) };
            newProgGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            newProgGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(8) });
            newProgGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });

            var newProgInput = new TextBox { Style = (Style)FindResource("SimpleBox") };
            var newProgBtn = new Button { Style = (Style)FindResource("DarkBtn"), Content = Tr("صنع برنامج جديد", "Créer programme", "New Program") };

            void DoCreateProg()
            {
                if (string.IsNullOrWhiteSpace(newProgInput.Text)) return;
                var created = new CustomProgramme { Name = newProgInput.Text.Trim() };
                _state.Programmes.Add(created);
                _state.ActiveProgrammeId = created.Id;
                SaveState();
                Render();
            }

            newProgBtn.Click += (_, _) => DoCreateProg();
            newProgInput.KeyDown += (_, e) => { if (e.Key == Key.Enter) DoCreateProg(); };

            Grid.SetColumn(newProgInput, 0);
            Grid.SetColumn(newProgBtn, 2);
            newProgGrid.Children.Add(newProgInput);
            newProgGrid.Children.Add(newProgBtn);
            progBoxStack.Children.Add(newProgGrid);

            var chipsWrap = new WrapPanel();
            foreach (var p in _state.Programmes)
            {
                var chipBtn = new Button
                {
                    Style = (Style)FindResource(p.Id == prog.Id ? "DarkBtn" : "LightBtn"),
                    Content = p.Name,
                    Margin = new Thickness(0, 0, 6, 6),
                    Padding = new Thickness(12, 6, 12, 6)
                };
                chipBtn.Click += (_, _) =>
                {
                    _state.ActiveProgrammeId = p.Id;
                    _editingItemId = null;
                    SaveState();
                    Render();
                };
                chipsWrap.Children.Add(chipBtn);
            }
            progBoxStack.Children.Add(chipsWrap);
            progBox.Child = progBoxStack;
            ContentArea.Children.Add(progBox);

            // Active Programme header
            var activeHead = new DockPanel { Margin = new Thickness(0, 0, 0, 12) };
            if (_state.Programmes.Count > 1)
            {
                var delProgBtn = new Button
                {
                    Style = (Style)FindResource("LightBtn"),
                    Content = Tr("حذف البرنامج", "Supprimer", "Delete Program"),
                    Foreground = new SolidColorBrush(Color.FromRgb(220, 38, 38))
                };
                delProgBtn.Click += (_, _) =>
                {
                    _state.Programmes.Remove(prog);
                    _state.ActiveProgrammeId = _state.Programmes[0].Id;
                    SaveState();
                    Render();
                };
                DockPanel.SetDock(delProgBtn, Dock.Right);
                activeHead.Children.Add(delProgBtn);
            }
            int doneCount = prog.Items.Count(x => x.Done);
            activeHead.Children.Add(new TextBlock
            {
                Text = $"{prog.Name}  ({doneCount} / {prog.Items.Count})",
                FontSize = 16.5,
                FontWeight = FontWeights.Bold,
                Foreground = (Brush)FindResource("DarkBrush"),
                VerticalAlignment = VerticalAlignment.Center
            });
            ContentArea.Children.Add(activeHead);

            // Add task to programme
            var addGrid = new Grid { Margin = new Thickness(0, 0, 0, 16) };
            addGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(82) });
            addGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(6) });
            addGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(82) });
            addGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(8) });
            addGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            addGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(8) });
            addGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });

            var fromBox = new TextBox { Style = (Style)FindResource("SimpleBox"), Text = "08:00", HorizontalContentAlignment = HorizontalAlignment.Center };
            var toBox = new TextBox { Style = (Style)FindResource("SimpleBox"), Text = "09:00", HorizontalContentAlignment = HorizontalAlignment.Center };
            var taskBox = new TextBox { Style = (Style)FindResource("SimpleBox") };
            var addTaskBtn = new Button { Style = (Style)FindResource("DarkBtn"), Content = Tr("إضافة", "Ajouter", "Add") };

            void DoAddProgTask()
            {
                if (string.IsNullOrWhiteSpace(taskBox.Text)) return;
                prog.Items.Add(new SimpleCheckItem
                {
                    FromTime = fromBox.Text.Trim(),
                    ToTime = toBox.Text.Trim(),
                    Title = taskBox.Text.Trim()
                });
                SaveState();
                Render();
            }

            addTaskBtn.Click += (_, _) => DoAddProgTask();
            taskBox.KeyDown += (_, e) => { if (e.Key == Key.Enter) DoAddProgTask(); };

            Grid.SetColumn(fromBox, 0);
            Grid.SetColumn(toBox, 2);
            Grid.SetColumn(taskBox, 4);
            Grid.SetColumn(addTaskBtn, 6);
            addGrid.Children.Add(fromBox);
            addGrid.Children.Add(toBox);
            addGrid.Children.Add(taskBox);
            addGrid.Children.Add(addTaskBtn);
            ContentArea.Children.Add(addGrid);

            if (prog.Items.Count == 0)
            {
                ContentArea.Children.Add(MakeEmptyState(Tr(
                    "البرنامج فارغ — اكتب الوقت والمهمة من الفوق وابدا اصنع برنامجك وحدك.",
                    "Programme vide — ajoutez une heure et une tâche ci-dessus.",
                    "Program is empty — set a time and add your first task above."
                )));
            }
            else
            {
                foreach (var item in prog.Items.OrderBy(x => x.FromTime))
                {
                    string timeRange = string.IsNullOrWhiteSpace(item.ToTime) ? item.FromTime : $"{item.FromTime} - {item.ToTime}";
                    ContentArea.Children.Add(MakeEditableTaskRow(
                        item,
                        item.Title,
                        timeRange,
                        () => { item.Done = !item.Done; SaveState(); Render(); },
                        () => { prog.Items.Remove(item); SaveState(); Render(); }
                    ));
                }
            }
            return;
        }

        /* ==================== 2. SALAT ==================== */
        if (_currentTab == "salat")
        {
            int done = _state.Salat.Count(x => x.Done);
            ContentArea.Children.Add(MakeTitle($"{Tr("الصلاة", "Prière", "Prayer")}  ({done} / {_state.Salat.Count})"));

            ContentArea.Children.Add(MakeSingleAddRow(Tr("إضافة", "Ajouter", "Add"), text =>
            {
                _state.Salat.Add(new SimpleCheckItem { Title = text, Fixed = false });
                SaveState();
                Render();
            }));

            foreach (var p in _state.Salat)
            {
                string display = p.Fixed ? PrayerName(p.Id) : p.Title;
                ContentArea.Children.Add(MakeEditableTaskRow(
                    p,
                    display,
                    null,
                    () => { p.Done = !p.Done; SaveState(); Render(); },
                    p.Fixed ? null : () => { _state.Salat.Remove(p); SaveState(); Render(); }
                ));
            }
            return;
        }

        /* ==================== 3. NOTES ==================== */
        if (_currentTab == "notes")
        {
            ContentArea.Children.Add(MakeTitle(Tr("الملاحظات", "Notes", "Notes")));

            var noteInput = new TextBox
            {
                Style = (Style)FindResource("SimpleBox"),
                AcceptsReturn = true,
                TextWrapping = TextWrapping.Wrap,
                Height = 84,
                VerticalContentAlignment = VerticalAlignment.Top,
                Margin = new Thickness(0, 0, 0, 8)
            };
            var saveBtn = new Button
            {
                Style = (Style)FindResource("DarkBtn"),
                Content = Tr("حفظ الملاحظة", "Enregistrer la note", "Save Note"),
                HorizontalAlignment = HorizontalAlignment.Left,
                Margin = new Thickness(0, 0, 0, 18)
            };
            saveBtn.Click += (_, _) =>
            {
                if (string.IsNullOrWhiteSpace(noteInput.Text)) return;
                _state.Notes.Insert(0, new SimpleNoteItem { Text = noteInput.Text.Trim() });
                SaveState();
                Render();
            };

            ContentArea.Children.Add(noteInput);
            ContentArea.Children.Add(saveBtn);

            if (_state.Notes.Count == 0)
            {
                ContentArea.Children.Add(MakeEmptyState(Tr(
                    "لا توجد ملاحظات — اكتب ملاحظتك الأولى من الفوق.",
                    "Aucune note — écrivez votre première note ci-dessus.",
                    "No notes yet — write your first note above."
                )));
            }
            else
            {
                foreach (var n in _state.Notes)
                {
                    var b = new Border
                    {
                        Background = new SolidColorBrush(Color.FromRgb(250, 250, 250)),
                        BorderBrush = (Brush)FindResource("BorderGray"),
                        BorderThickness = new Thickness(1),
                        CornerRadius = new CornerRadius(10),
                        Padding = new Thickness(14),
                        Margin = new Thickness(0, 0, 0, 10)
                    };
                    var dp = new DockPanel();
                    var del = new Button { Style = (Style)FindResource("LightBtn"), Content = Tr("حذف", "Supprimer", "Delete"), VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(10, 0, 0, 0) };
                    del.Click += (_, _) => { _state.Notes.Remove(n); SaveState(); Render(); };
                    DockPanel.SetDock(del, Dock.Right);
                    dp.Children.Add(del);
                    dp.Children.Add(new TextBlock
                    {
                        Text = n.Text,
                        FontSize = 14.5,
                        Foreground = (Brush)FindResource("DarkBrush"),
                        TextWrapping = TextWrapping.Wrap,
                        VerticalAlignment = VerticalAlignment.Center
                    });
                    b.Child = dp;
                    ContentArea.Children.Add(b);
                }
            }
            return;
        }

        /* ==================== 4. TASKS / KRAYA ==================== */
        var (header, list) = _currentTab == "tasks"
            ? (Tr("مهامي", "Mes Tâches", "My Tasks"), _state.Tasks)
            : (Tr("القراية", "Études", "Study"), _state.Kraya);

        int doneList = list.Count(x => x.Done);
        ContentArea.Children.Add(MakeTitle($"{header}  ({doneList} / {list.Count})"));

        ContentArea.Children.Add(MakeSingleAddRow(Tr("إضافة", "Ajouter", "Add"), text =>
        {
            list.Add(new SimpleCheckItem { Title = text });
            SaveState();
            Render();
        }));

        if (list.Count == 0)
        {
            ContentArea.Children.Add(MakeEmptyState(Tr(
                "القائمة فارغة — زيد مهامك وحدك من الخانة الفوق.",
                "Liste vide — ajoutez vos propres tâches ci-dessus.",
                "List is empty — add your own tasks above."
            )));
        }
        else
        {
            foreach (var item in list)
            {
                ContentArea.Children.Add(MakeEditableTaskRow(
                    item,
                    item.Title,
                    null,
                    () => { item.Done = !item.Done; SaveState(); Render(); },
                    () => { list.Remove(item); SaveState(); Render(); }
                ));
            }
        }
    }

    private UIElement MakeSingleAddRow(string btnText, Action<string> onAdd)
    {
        var gRow = new Grid { Margin = new Thickness(0, 0, 0, 16) };
        gRow.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        gRow.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(8) });
        gRow.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });

        var gBox = new TextBox { Style = (Style)FindResource("SimpleBox") };
        var gBtn = new Button { Style = (Style)FindResource("DarkBtn"), Content = btnText };

        void Trigger()
        {
            if (string.IsNullOrWhiteSpace(gBox.Text)) return;
            onAdd(gBox.Text.Trim());
        }

        gBtn.Click += (_, _) => Trigger();
        gBox.KeyDown += (_, e) => { if (e.Key == Key.Enter) Trigger(); };

        Grid.SetColumn(gBox, 0);
        Grid.SetColumn(gBtn, 2);
        gRow.Children.Add(gBox);
        gRow.Children.Add(gBtn);
        return gRow;
    }

    private UIElement MakeEditableTaskRow(SimpleCheckItem item, string displayText, string? timeLabel, Action onToggle, Action? onDelete)
    {
        var b = new Border
        {
            Background = new SolidColorBrush(item.Done ? Color.FromRgb(240, 253, 244) : Color.FromRgb(255, 255, 255)),
            BorderBrush = new SolidColorBrush(item.Done ? Color.FromRgb(187, 247, 208) : Color.FromRgb(229, 231, 235)),
            BorderThickness = new Thickness(1),
            CornerRadius = new CornerRadius(10),
            Padding = new Thickness(14, 10, 14, 10),
            Margin = new Thickness(0, 0, 0, 8)
        };

        if (_editingItemId == item.Id)
        {
            var editGrid = new Grid();
            editGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            editGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(8) });
            editGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            editGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(6) });
            editGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });

            var editBox = new TextBox { Style = (Style)FindResource("SimpleBox"), Text = item.Title };
            var saveBtn = new Button { Style = (Style)FindResource("DarkBtn"), Content = Tr("حفظ", "Enregistrer", "Save"), Padding = new Thickness(12, 6, 12, 6) };
            var cancelBtn = new Button { Style = (Style)FindResource("LightBtn"), Content = Tr("إلغاء", "Annuler", "Cancel") };

            saveBtn.Click += (_, _) =>
            {
                if (!string.IsNullOrWhiteSpace(editBox.Text))
                    item.Title = editBox.Text.Trim();
                _editingItemId = null;
                SaveState();
                Render();
            };
            cancelBtn.Click += (_, _) => { _editingItemId = null; Render(); };

            Grid.SetColumn(editBox, 0);
            Grid.SetColumn(saveBtn, 2);
            Grid.SetColumn(cancelBtn, 4);
            editGrid.Children.Add(editBox);
            editGrid.Children.Add(saveBtn);
            editGrid.Children.Add(cancelBtn);
            b.Child = editGrid;
            return b;
        }

        var dp = new DockPanel();

        if (onDelete != null)
        {
            var delBtn = new Button { Style = (Style)FindResource("LightBtn"), Content = Tr("حذف", "Supprimer", "Delete"), Margin = new Thickness(6, 0, 0, 0) };
            delBtn.Click += (_, _) => onDelete();
            DockPanel.SetDock(delBtn, Dock.Right);
            dp.Children.Add(delBtn);
        }

        if (!item.Fixed)
        {
            var editBtn = new Button { Style = (Style)FindResource("LightBtn"), Content = Tr("تعديل", "Modifier", "Edit"), Margin = new Thickness(6, 0, 0, 0) };
            editBtn.Click += (_, _) => { _editingItemId = item.Id; Render(); };
            DockPanel.SetDock(editBtn, Dock.Right);
            dp.Children.Add(editBtn);
        }

        var toggleBtn = new Button
        {
            Style = (Style)FindResource(item.Done ? "DarkBtn" : "LightBtn"),
            Content = item.Done ? Tr("✓ تم", "✓ Fait", "✓ Done") : Tr("تحديد", "Valider", "Check"),
            Padding = new Thickness(12, 5, 12, 5),
            Margin = new Thickness(8, 0, 0, 0)
        };
        toggleBtn.Click += (_, _) => onToggle();
        DockPanel.SetDock(toggleBtn, Dock.Right);
        dp.Children.Add(toggleBtn);

        var leftStack = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
        if (!string.IsNullOrWhiteSpace(timeLabel))
        {
            leftStack.Children.Add(new Border
            {
                Background = new SolidColorBrush(Color.FromRgb(243, 244, 246)),
                CornerRadius = new CornerRadius(6),
                Padding = new Thickness(8, 3, 8, 3),
                Margin = new Thickness(0, 0, 10, 0),
                Child = new TextBlock
                {
                    Text = timeLabel,
                    FontFamily = new FontFamily("Consolas"),
                    FontSize = 12.5,
                    FontWeight = FontWeights.Bold,
                    Foreground = (Brush)FindResource("DarkBrush")
                }
            });
        }
        leftStack.Children.Add(new TextBlock
        {
            Text = displayText,
            FontSize = 15,
            FontWeight = FontWeights.SemiBold,
            Foreground = new SolidColorBrush(item.Done ? Color.FromRgb(156, 163, 175) : Color.FromRgb(17, 24, 39)),
            TextDecorations = item.Done ? TextDecorations.Strikethrough : null,
            VerticalAlignment = VerticalAlignment.Center
        });
        dp.Children.Add(leftStack);

        b.Child = dp;
        return b;
    }

    private static TextBlock MakeTitle(string text) => new()
    {
        Text = text,
        FontSize = 20,
        FontWeight = FontWeights.Black,
        Foreground = new SolidColorBrush(Color.FromRgb(17, 24, 39)),
        Margin = new Thickness(0, 0, 0, 16)
    };

    private static Border MakeEmptyState(string text) => new()
    {
        BorderBrush = new SolidColorBrush(Color.FromRgb(229, 231, 235)),
        BorderThickness = new Thickness(1),
        CornerRadius = new CornerRadius(10),
        Padding = new Thickness(18, 28, 18, 28),
        Child = new TextBlock
        {
            Text = text,
            Foreground = new SolidColorBrush(Color.FromRgb(156, 163, 175)),
            FontSize = 14,
            HorizontalAlignment = HorizontalAlignment.Center,
            TextAlignment = TextAlignment.Center
        }
    };

    private void OnLangAr(object sender, RoutedEventArgs e) { _state.Lang = "ar"; SaveState(); ApplyLanguageAndRender(); }
    private void OnLangFr(object sender, RoutedEventArgs e) { _state.Lang = "fr"; SaveState(); ApplyLanguageAndRender(); }
    private void OnLangEn(object sender, RoutedEventArgs e) { _state.Lang = "en"; SaveState(); ApplyLanguageAndRender(); }

    private void OnTabProgrammes(object sender, RoutedEventArgs e) => SelectTab("programmes");
    private void OnTabTasks(object sender, RoutedEventArgs e)      => SelectTab("tasks");
    private void OnTabSalat(object sender, RoutedEventArgs e)      => SelectTab("salat");
    private void OnTabKraya(object sender, RoutedEventArgs e)      => SelectTab("kraya");
    private void OnTabNotes(object sender, RoutedEventArgs e)      => SelectTab("notes");

    private void OnResetAllClick(object sender, RoutedEventArgs e)
    {
        foreach (var p in _state.Programmes) foreach (var x in p.Items) x.Done = false;
        foreach (var x in _state.Tasks) x.Done = false;
        foreach (var x in _state.Salat) x.Done = false;
        foreach (var x in _state.Kraya) x.Done = false;
        SaveState();
        Render();
    }
}
