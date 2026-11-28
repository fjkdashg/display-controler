// ============================================================================
// SensorAutoRotate.cs — 传感器转屏代理（托盘程序，开机自启动）
//
// 功能：
//   轮询 Windows SimpleOrientationSensor (SDO) —— 该传感器由 Windows 从
//   ESP32-S3 HID 加速度计派生（实测方向跟随板子转动），把方向映射为显示器
//   旋转角度并直接下发改主显示器，绕过 Desktop 机箱类型 (chassis=3) 下
//   Windows 不自动转屏的策略限制。
//
// 命令行：
//   (无参数)           托盘常驻模式：持续监听 SDO，方向稳定后自动转屏
//   --once             读取一次 SDO 当前方向并输出，然后退出（诊断用）
//   --set 0|90|180|270 立即把主显示器旋转到指定角度后退出（测试用）
//   --remove-autorun   删除开机自启动注册表项
//
// 编译（系统自带编译器，零依赖）：
//   csc /nologo /target:winexe /optimize+ SensorAutoRotate.cs
//       /r:System.dll /r:System.Core.dll /r:System.Drawing.dll
//       /r:System.Windows.Forms.dll
//       /r:C:\Windows\System32\WinMetadata\Windows.Foundation.winmd
//       /r:C:\Windows\System32\WinMetadata\Windows.Devices.winmd
//
// 日志：%LOCALAPPDATA%\SensorAutoRotate\log.txt
// ============================================================================

using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using Windows.Devices.Sensors;

namespace SensorAutoRotate
{
    static class Program
    {
        // ------------------------------------------------------------------
        // 配置
        // ------------------------------------------------------------------
        // 板子转 90°/270° 时屏幕转向若相反，把此值改为 true（交换 90/270）
        const bool INVERT_LEFT_RIGHT = false;
        // SDO 方向需连续稳定 N 次(每次 500ms)才触发转屏（防抖）
        const int STABLE_POLLS = 3;
        const int POLL_MS = 500;

        // ------------------------------------------------------------------
        // DEVMODE / 显示器 P/Invoke
        // ------------------------------------------------------------------
        const uint DM_PELSWIDTH = 0x00080000;
        const uint DM_PELSHEIGHT = 0x00100000;
        const uint DM_DISPLAYORIENTATION = 0x00000080;
        const int ENUM_CURRENT_SETTINGS = -1;
        const int DISP_CHANGE_SUCCESSFUL = 0;
        const uint CDS_UPDATEREGISTRY = 0x00000001;

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        struct DEVMODE
        {
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmDeviceName;
            public ushort dmSpecVersion;
            public ushort dmDriverVersion;
            public ushort dmSize;
            public ushort dmDriverExtra;
            public uint dmFields;
            public int dmPositionX;      // POINTL（union 起始）
            public int dmPositionY;
            public uint dmDisplayOrientation;
            public uint dmDisplayFixedOutput;
            public short dmColor;
            public short dmDuplex;
            public short dmYResolution;
            public short dmTTOption;
            public short dmCollate;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmFormName;
            public ushort dmLogPixels;
            public uint dmBitsPerPel;
            public uint dmPelsWidth;
            public uint dmPelsHeight;
            public uint dmDisplayFlags;  // union dmNup
            public uint dmDisplayFrequency;
            public uint dmICMMethod;
            public uint dmICMIntent;
            public uint dmMediaType;
            public uint dmDitherType;
            public uint dmReserved1;
            public uint dmReserved2;
            public uint dmPanningWidth;
            public uint dmPanningHeight;
        }

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        static extern bool EnumDisplaySettingsW(string deviceName, int modeNum, ref DEVMODE dm);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        static extern int ChangeDisplaySettingsExW(string deviceName, ref DEVMODE dm,
            IntPtr hwnd, uint flags, IntPtr lParam);

        [DllImport("kernel32.dll")]
        static extern bool AttachConsole(int pid);

        // ------------------------------------------------------------------
        // 日志
        // ------------------------------------------------------------------
        static string LogPath()
        {
            string dir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "SensorAutoRotate");
            Directory.CreateDirectory(dir);
            return Path.Combine(dir, "log.txt");
        }

        static void Log(string msg)
        {
            try
            {
                string path = LogPath();
                var fi = new FileInfo(path);
                if (fi.Exists && fi.Length > 512 * 1024) fi.Delete(); // 防止无限增长
                File.AppendAllText(path,
                    string.Format("[{0:yyyy-MM-dd HH:mm:ss}] {1}{2}", DateTime.Now, msg, Environment.NewLine));
            }
            catch { /* 日志失败不影响主流程 */ }
        }

        // ------------------------------------------------------------------
        // SDO → 显示器角度映射
        // ------------------------------------------------------------------
        /// <summary>返回 DMDO 角度 (0/1/2/3)；Faceup/Facedown/Unknown 返回 -1（保持现状）</summary>
        static int MapOrientation(SimpleOrientation o)
        {
            switch (o)
            {
                case SimpleOrientation.NotRotated: return 0;
                case SimpleOrientation.Rotated90DegreesCounterclockwise:
                    return INVERT_LEFT_RIGHT ? 3 : 1;
                case SimpleOrientation.Rotated180DegreesCounterclockwise: return 2;
                case SimpleOrientation.Rotated270DegreesCounterclockwise:
                    return INVERT_LEFT_RIGHT ? 1 : 3;
                default: return -1;
            }
        }

        static string SdoName(SimpleOrientation o)
        {
            switch (o)
            {
                case SimpleOrientation.Unknown: return "Unknown";
                case SimpleOrientation.NotRotated: return "NotRotated(0°)";
                case SimpleOrientation.Rotated90DegreesCounterclockwise: return "Rotated90CCW";
                case SimpleOrientation.Rotated180DegreesCounterclockwise: return "Rotated180CCW";
                case SimpleOrientation.Rotated270DegreesCounterclockwise: return "Rotated270CCW";
                case SimpleOrientation.Faceup: return "Faceup";
                case SimpleOrientation.Facedown: return "Facedown";
                default: return "?" + o;
            }
        }

        static string DmdoName(uint dmdo)
        {
            switch (dmdo)
            {
                case 0: return "0°";
                case 1: return "90°";
                case 2: return "180°";
                case 3: return "270°";
                default: return "?" + dmdo;
            }
        }

        // ------------------------------------------------------------------
        // 当前显示器旋转状态
        // ------------------------------------------------------------------
        static uint GetCurrentOrientation()
        {
            var dm = new DEVMODE();
            dm.dmSize = (ushort)Marshal.SizeOf(typeof(DEVMODE));
            if (EnumDisplaySettingsW(null, ENUM_CURRENT_SETTINGS, ref dm))
                return dm.dmDisplayOrientation;
            return 0xFFFFFFFF;
        }

        // ------------------------------------------------------------------
        // 应用旋转。返回 DISP_CHANGE 结果码，0 = 成功
        // ------------------------------------------------------------------
        static int ApplyRotation(uint target)
        {
            var dm = new DEVMODE();
            dm.dmSize = (ushort)Marshal.SizeOf(typeof(DEVMODE));
            if (!EnumDisplaySettingsW(null, ENUM_CURRENT_SETTINGS, ref dm))
            {
                Log("ApplyRotation: EnumDisplaySettings 失败");
                return -1;
            }

            uint cur = dm.dmDisplayOrientation;
            if (cur == target)
                return DISP_CHANGE_SUCCESSFUL;

            // 旋转 90/270 时需要交换分辨率
            bool curPortrait = (cur == 1 || cur == 3);
            bool tgtPortrait = (target == 1 || target == 3);
            if (curPortrait != tgtPortrait)
            {
                uint w = dm.dmPelsWidth;
                dm.dmPelsWidth = dm.dmPelsHeight;
                dm.dmPelsHeight = w;
            }

            dm.dmDisplayOrientation = target;
            dm.dmFields |= DM_PELSWIDTH | DM_PELSHEIGHT | DM_DISPLAYORIENTATION;

            int r = ChangeDisplaySettingsExW(null, ref dm, IntPtr.Zero, 0, IntPtr.Zero);
            if (r != DISP_CHANGE_SUCCESSFUL)
            {
                Log("ApplyRotation: 动态应用失败 r=" + r + "，重试 CDS_UPDATEREGISTRY");
                r = ChangeDisplaySettingsExW(null, ref dm, IntPtr.Zero, CDS_UPDATEREGISTRY, IntPtr.Zero);
            }
            Log("ApplyRotation: " + DmdoName(cur) + " -> " + DmdoName(target) + ", r=" + r);
            return r;
        }

        // ------------------------------------------------------------------
        // 开机自启动注册表项（HKCU，无需管理员）
        // ------------------------------------------------------------------
        const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
        const string RunValueName = "SensorAutoRotate";

        static string ExePath()
        {
            return Process.GetCurrentProcess().MainModule.FileName;
        }

        static void SetAutoRun(bool enable)
        {
            using (var key = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(RunKey, true))
            {
                if (key == null) return;
                if (enable)
                {
                    key.SetValue(RunValueName, "\"" + ExePath() + "\"", Microsoft.Win32.RegistryValueKind.String);
                    Log("SetAutoRun: 已注册开机自启动 -> " + ExePath());
                }
                else
                {
                    if (key.GetValue(RunValueName) != null)
                    {
                        key.DeleteValue(RunValueName, false);
                        Log("SetAutoRun: 已删除开机自启动");
                    }
                }
            }
        }

        // ------------------------------------------------------------------
        // 主入口
        // ------------------------------------------------------------------
        [STAThread]
        static void Main(string[] args)
        {
            bool createdNew;
            using (var mutex = new Mutex(true, @"Local\SensorAutoRotateMutex", out createdNew))
            {
                if (!createdNew)
                {
                    Log("已有实例在运行，退出");
                    return;
                }

                string arg = args.Length > 0 ? args[0].ToLowerInvariant() : "";
                switch (arg)
                {
                    case "--once":
                        AttachConsole(-1);
                        DoOnce();
                        break;
                    case "--set":
                        AttachConsole(-1);
                        DoSet(args);
                        break;
                    case "--remove-autorun":
                        AttachConsole(-1);
                        SetAutoRun(false);
                        Console.WriteLine("开机自启动已移除。");
                        break;
                    default:
                        RunTray();
                        break;
                }
            }
        }

        static void DoOnce()
        {
            var s = SimpleOrientationSensor.GetDefault();
            if (s == null)
            {
                Console.WriteLine("SimpleOrientationSensor: 未找到（设备未连接或不可用）");
                Log("--once: SDO 未找到");
                return;
            }
            var o = s.GetCurrentOrientation();
            int dmdo = MapOrientation(o);
            uint cur = GetCurrentOrientation();
            Console.WriteLine("SDO 设备   : " + s.DeviceId);
            Console.WriteLine("当前方向   : " + SdoName(o));
            Console.WriteLine("映射角度   : " + (dmdo < 0 ? "(保持现状)" : DmdoName((uint)dmdo)));
            Console.WriteLine("显示器状态 : " + DmdoName(cur));
            Log("--once: SDO=" + SdoName(o) + " -> DMDO=" + dmdo + ", display=" + DmdoName(cur));
        }

        static void DoSet(string[] args)
        {
            uint target;
            if (args.Length < 2 || !uint.TryParse(args[1], out target) || target > 3)
            {
                Console.WriteLine("用法: SensorAutoRotate --set 0|90|180|270");
                return;
            }
            int r = ApplyRotation(target);
            Console.WriteLine(r == DISP_CHANGE_SUCCESSFUL
                ? "已旋转到 " + DmdoName(target)
                : "旋转失败，错误码 " + r);
        }

        // ------------------------------------------------------------------
        // 托盘常驻模式
        // ------------------------------------------------------------------
        static SimpleOrientationSensor _sensor;
        static System.Windows.Forms.Timer _timer;
        static NotifyIcon _tray;
        static int _pendingTarget = -1;
        static int _stableCount = 0;
        static uint _applied;
        static bool _paused = false;

        static void RunTray()
        {
            _sensor = SimpleOrientationSensor.GetDefault();
            if (_sensor == null)
            {
                Log("启动失败: SimpleOrientationSensor 未找到");
                MessageBox.Show("未找到 SimpleOrientationSensor（传感器板未连接？）。\n程序退出。",
                    "SensorAutoRotate", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            try { _sensor.ReportInterval = Math.Max(_sensor.MinimumReportInterval, 100); } catch { }

            _applied = GetCurrentOrientation();
            Log("托盘模式启动。SDO=" + _sensor.DeviceId.Substring(_sensor.DeviceId.LastIndexOf('&') + 1)
                + ", 显示器当前=" + DmdoName(_applied)
                + ", SDO当前=" + SdoName(_sensor.GetCurrentOrientation()));

            var menu = new ContextMenuStrip();
            var miPause = new ToolStripMenuItem("暂停监听", null, (s, e) =>
            {
                _paused = !_paused;
                miPause.Text = _paused ? "恢复监听" : "暂停监听";
                Log(_paused ? "用户暂停监听" : "用户恢复监听");
            });
            menu.Items.Add(new ToolStripMenuItem("立即应用当前方向", null, (s, e) =>
            {
                int t = MapOrientation(_sensor.GetCurrentOrientation());
                if (t >= 0) { ApplyRotation((uint)t); _applied = GetCurrentOrientation(); }
            }));
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(miPause);
            menu.Items.Add(new ToolStripMenuItem("打开日志", null, (s, e) =>
            {
                try { Process.Start("notepad.exe", LogPath()); } catch { }
            }));
            menu.Items.Add(new ToolStripMenuItem("退出", null, (s, e) => Application.Exit()));

            _tray = new NotifyIcon
            {
                Icon = SystemIcons.Application,
                Text = "传感器转屏代理 (运行中)",
                ContextMenuStrip = menu,
                Visible = true
            };

            _timer = new System.Windows.Forms.Timer { Interval = POLL_MS };
            _timer.Tick += (s, e) => Poll();
            _timer.Start();

            Application.Run();
            _tray.Visible = false;
            Log("退出托盘模式");
        }

        static void Poll()
        {
            if (_paused) return;
            try
            {
                var o = _sensor.GetCurrentOrientation();
                int target = MapOrientation(o);
                if (target < 0) { _stableCount = 0; return; }

                if (target == _pendingTarget) _stableCount++;
                else { _pendingTarget = target; _stableCount = 1; }

                if (_stableCount >= STABLE_POLLS && (uint)target != _applied)
                {
                    Log("方向稳定 " + SdoName(o) + " -> 转 " + DmdoName((uint)target));
                    if (ApplyRotation((uint)target) == DISP_CHANGE_SUCCESSFUL)
                    {
                        _applied = (uint)target;
                        _tray.Text = "传感器转屏代理 (当前 " + DmdoName(_applied) + ")";
                    }
                }
            }
            catch (Exception ex)
            {
                Log("Poll 异常: " + ex.Message);
            }
        }
    }
}
