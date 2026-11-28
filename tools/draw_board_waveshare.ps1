Add-Type -AssemblyName System.Drawing

$W = 1600; $H = 1000
$bmp = [System.Drawing.Bitmap]::new($W, $H)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
$g.Clear([System.Drawing.Color]::White)

function Rect([float]$x, [float]$y, [float]$w, [float]$h) {
  return [System.Drawing.RectangleF]::new($x, $y, $w, $h)
}
function Font([string]$name, [float]$size, [bool]$bold) {
  if ($bold) { return [System.Drawing.Font]::new($name, $size, [System.Drawing.FontStyle]::Bold) }
  return [System.Drawing.Font]::new($name, $size)
}

$fTitle = Font "Microsoft YaHei" 28 $true
$fSub   = Font "Microsoft YaHei" 15 $false
$fH2    = Font "Microsoft YaHei" 18 $true
$fMono  = Font "Consolas" 16 $true
$fSmall = Font "Microsoft YaHei" 13 $false

$cText = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(32, 37, 45))
$cGray = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(105, 112, 122))
$cWhite = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::White)
$cBlue = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(30, 110, 220))
$cGreen = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(24, 150, 88))

$sfCenter = [System.Drawing.StringFormat]::new()
$sfCenter.Alignment = [System.Drawing.StringAlignment]::Center
$sfCenter.LineAlignment = [System.Drawing.StringAlignment]::Center

$sfLeft = [System.Drawing.StringFormat]::new()
$sfLeft.Alignment = [System.Drawing.StringAlignment]::Near

# ---------- 标题 ----------
$g.DrawString("微雪 ESP32-S3-LCD-1.28 → Windows 显示方向自动旋转", $fTitle, $cText, (Rect 0 30 $W 50), $sfCenter)
$g.DrawString("IMU 已在板上，不需要外接 MPU6050；整机只需要一根 USB-C 线", $fSub, $cGray, (Rect 0 84 $W 30), $sfCenter)

# ---------- 左侧：圆板 ----------
$cx = 380; $cy = 450; $r = 210
$boardFill = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(232, 241, 251))
$boardPen = [System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(150, 170, 200), 4)
$g.FillEllipse($boardFill, ($cx - $r), ($cy - $r), (2 * $r), (2 * $r))
$g.DrawEllipse($boardPen, ($cx - $r), ($cy - $r), (2 * $r), (2 * $r))

# 圆屏
$sr = 132
$scrFill = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(16, 20, 24))
$g.FillEllipse($scrFill, ($cx - $sr), ($cy - $sr), (2 * $sr), (2 * $sr))
$g.DrawString("GC9A01A", (Font "Microsoft YaHei" 16 $true), $cWhite, (Rect ($cx - $sr) ($cy - 46) (2 * $sr) 28), $sfCenter)
$g.DrawString("240 × 240", (Font "Consolas" 14 $false), [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(140, 200, 255)),
  (Rect ($cx - $sr) ($cy - 16) (2 * $sr) 24), $sfCenter)
$g.DrawString("可选：显示角度", $fSmall, [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(130, 140, 150)),
  (Rect ($cx - $sr) ($cy + 14) (2 * $sr) 22), $sfCenter)

# 板载 IMU 标记（圆屏右下角外）
$imuX = $cx + 96; $imuY = $cy + 96
$imuFill = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(255, 236, 220))
$imuPen = [System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(220, 120, 40), 3)
$g.FillRectangle($imuFill, $imuX, $imuY, 92, 58)
$g.DrawRectangle($imuPen, $imuX, $imuY, 92, 58)
$g.DrawString("QMI8658", (Font "Consolas" 12 $true), $cText, (Rect $imuX ($imuY + 6) 92 18), $sfCenter)
$g.DrawString("六轴 IMU", $fSmall, $cGray, (Rect $imuX ($imuY + 26) 92 20), $sfCenter)

# USB-C 口
$usbX = $cx - 42; $usbW = 84
$usbY = ($cy - $r) - 20
$usbFill = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(70, 78, 90))
$g.FillRectangle($usbFill, $usbX, $usbY, $usbW, 24)

# ---------- 连线到电脑 ----------
$cablePen = [System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(120, 130, 145), 5)
$g.DrawLine($cablePen, $cx, $usbY, $cx, 168)
$g.DrawLine($cablePen, $cx, 168, 900, 168)
$g.DrawLine($cablePen, 900, 168, 900, 300)

$g.DrawString("USB-C → CH343P → COM 端口 115200", (Font "Microsoft YaHei" 14 $true), $cBlue, (Rect ($cx + 20) 192 520 26), $sfLeft)
$g.DrawString("（这块板的 USB 只走 UART，不是 S3 原生 USB）", $fSmall, $cGray, (Rect ($cx + 20) 220 490 22), $sfLeft)

# ---------- 右侧：电脑 ----------
$pcX = 900; $pcY = 300; $pcW = 420; $pcH = 360
$pcFill = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(246, 248, 250))
$pcPen = [System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(90, 100, 115), 3)
$g.FillRectangle($pcFill, $pcX, $pcY, $pcW, $pcH)
$g.DrawRectangle($pcPen, $pcX, $pcY, $pcW, $pcH)

$g.DrawString("Windows PC", $fH2, $cText, (Rect $pcX ($pcY + 16) $pcW 30), $sfCenter)
$g.DrawString("Python 服务（方案 A）", $fSmall, $cGray, (Rect $pcX ($pcY + 48) $pcW 24), $sfCenter)

# 服务内部两步
$boxFill = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::White)
$b1 = [System.Drawing.RectangleF]::new(($pcX + 30), ($pcY + 90), ($pcW - 60), 78)
$b2 = [System.Drawing.RectangleF]::new(($pcX + 30), ($pcY + 190), ($pcW - 60), 86)
$g.FillRectangle($boxFill, $b1); $g.DrawRectangle($pcPen, ($pcX + 30), ($pcY + 90), ($pcW - 60), 78)
$g.FillRectangle($boxFill, $b2); $g.DrawRectangle($pcPen, ($pcX + 30), ($pcY + 190), ($pcW - 60), 86)

$g.DrawString("① 读取 COM 数据", $fH2, $cText, (Rect ($pcX + 40) ($pcY + 100) ($pcW - 80) 26), $sfLeft)
$g.DrawString("deg / stable / ang", $fSmall, $cGray, (Rect ($pcX + 40) ($pcY + 128) ($pcW - 80) 22), $sfLeft)

$g.DrawString("② 调用 Win32 旋转接口", $fH2, $cText, (Rect ($pcX + 40) ($pcY + 198) ($pcW - 80) 26), $sfLeft)
$g.DrawString("ChangeDisplaySettingsExW", (Font "Consolas" 13 $false), $cGray, (Rect ($pcX + 40) ($pcY + 226) ($pcW - 80) 20), $sfLeft)
$g.DrawString("0 / 90 / 180 / 270", $fSmall, $cGray, (Rect ($pcX + 40) ($pcY + 248) ($pcW - 80) 20), $sfLeft)

$arrowPen = [System.Drawing.Pen]::new($cGreen, 4)
$g.DrawLine($arrowPen, ($pcX + ($pcW / 2)), ($pcY + 168), ($pcX + ($pcW / 2)), ($pcY + 190))
$g.DrawLine($arrowPen, ($pcX + ($pcW / 2) - 10), ($pcY + 183), ($pcX + ($pcW / 2)), ($pcY + 192))
$g.DrawLine($arrowPen, ($pcX + ($pcW / 2) + 10), ($pcY + 183), ($pcX + ($pcW / 2)), ($pcY + 192))

$g.DrawString("显示器", $fH2, $cText, (Rect $pcX ($pcY + 292) $pcW 30), $sfCenter)
$g.DrawString("旋转 0.12 秒生效（实测）", $fSmall, $cGray, (Rect $pcX ($pcY + 322) $pcW 24), $sfCenter)

# ---------- 底部要点 ----------
$notes = @(
  "① IMU 已在板上（I2C：SDA=GPIO6、SCL=GPIO7），不要再买 MPU6050，也没有杜邦线要接",
  "② 这块板的 USB-C 经 CH343P 转 UART，GPIO19/20 未引出 → 无法做 HID 键盘，只能走串口方案",
  "③ Arduino IDE：开发板选 ESP32S3 Dev Module，USB CDC On Boot 必须 Disabled（否则 COM 端口没输出）",
  "④ 板载 LCD 是可选项：装 Arduino_GFX 库后把固件里 USE_LCD 改 true，屏上直接显示当前角度",
  "⑤ 传感器坐标：PCB 正放时 X 轴指屏幕右、Y 轴指屏幕上；装反了发 SETROT 180 即可，不用重烧"
)
$ny = 730
foreach ($n in $notes) {
  $g.DrawString($n, $fSub, $cText, (Rect 110 $ny 1400 30), $sfLeft)
  $ny += 44
}

$out = "C:\Users\Ander\Doubao\chats\2026-11-10\new-chat\display-auto-rotate\系统连接图-微雪S3-LCD-1.28.png"
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Output $out
