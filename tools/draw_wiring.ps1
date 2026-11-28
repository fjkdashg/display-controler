Add-Type -AssemblyName System.Drawing

$W = 1600; $H = 1140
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

$fTitle = Font "Microsoft YaHei" 30 $true
$fSub   = Font "Microsoft YaHei" 16 $false
$fH2    = Font "Microsoft YaHei" 20 $true
$fPin   = Font "Consolas" 21 $true
$fCn    = Font "Microsoft YaHei" 15 $false
$fSmall = Font "Microsoft YaHei" 14 $false

$cText = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(32, 37, 45))
$cGray = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(110, 118, 128))

$sfCenter = [System.Drawing.StringFormat]::new()
$sfCenter.Alignment = [System.Drawing.StringAlignment]::Center
$sfCenter.LineAlignment = [System.Drawing.StringAlignment]::Center

$sfLeft = [System.Drawing.StringFormat]::new()
$sfLeft.Alignment = [System.Drawing.StringAlignment]::Near

$sfRight = [System.Drawing.StringFormat]::new()
$sfRight.Alignment = [System.Drawing.StringAlignment]::Far

# ---------- 标题 ----------
$g.DrawString("MPU6050（GY-521） ↔ ESP32 接线图", $fTitle, $cText, (Rect 0 40 $W 60), $sfCenter)
$g.DrawString("4 根线搞定：VCC / GND / SCL / SDA   （AD0 接地 = 地址 0x68）", $fSub, $cGray, (Rect 0 108 $W 40), $sfCenter)

# ---------- 左：MPU6050 ----------
$mx = 120; $my = 240; $mw = 380; $mh = 520
$mFill = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(245, 247, 250))
$mPen = [System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(44, 62, 80), 4)
$g.FillRectangle($mFill, $mx, $my, $mw, $mh)
$g.DrawRectangle($mPen, $mx, $my, $mw, $mh)

$g.DrawString("MPU6050 模块", $fH2, $cText, (Rect $mx ($my + 24) $mw 40), $sfCenter)
$g.DrawString("GY-521", $fSmall, $cGray, (Rect $mx ($my + 68) $mw 30), $sfCenter)

# ---------- 右：ESP32 ----------
$ex = 1140; $ey = 180; $ew = 340; $eh = 660
$eFill = [System.Drawing.SolidBrush]::new([System.Drawing.Color]::FromArgb(236, 246, 238))
$ePen = [System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(30, 86, 49), 4)
$g.FillRectangle($eFill, $ex, $ey, $ew, $eh)
$g.DrawRectangle($ePen, $ex, $ey, $ew, $eh)

$g.DrawString("ESP32 开发板", $fH2, $cText, (Rect $ex ($ey + 24) $ew 40), $sfCenter)
$g.DrawString("S3 / C3 / 经典版通用接法", $fSmall, $cGray, (Rect $ex ($ey + 68) $ew 30), $sfCenter)

# ---------- 引脚与连线 ----------
$leftX = $mx + $mw
$rightX = $ex
$rowY = @(400, 470, 540, 610, 680)
$leftPins = @("VCC", "GND", "SCL", "SDA", "AD0")
$rightPins = @("3V3", "GND", "GPIO9", "GPIO8", "GND")
$leftCn = @("3.3V 供电", "地", "I2C 时钟", "I2C 数据", "接地 → 地址 0x68")
$rightCn = @("3.3V 输出", "地", "SCL", "SDA", "地")

$colors = @(
  [System.Drawing.Color]::FromArgb(214, 48, 49),
  [System.Drawing.Color]::FromArgb(45, 45, 45),
  [System.Drawing.Color]::FromArgb(30, 110, 220),
  [System.Drawing.Color]::FromArgb(24, 150, 88),
  [System.Drawing.Color]::FromArgb(150, 150, 150)
)

for ($i = 0; $i -lt 5; $i++) {
  $y = [float]$rowY[$i]
  $pen = [System.Drawing.Pen]::new($colors[$i], 6)
  if ($i -eq 4) { $pen.DashStyle = [System.Drawing.Drawing2D.DashStyle]::Dash }
  $g.DrawLine($pen, $leftX, $y, $rightX, $y)

  $dot = [System.Drawing.SolidBrush]::new($colors[$i])
  $g.FillEllipse($dot, ($leftX - 8), ($y - 8), 16, 16)
  $g.FillEllipse($dot, ($rightX - 8), ($y - 8), 16, 16)

  $g.DrawString($leftPins[$i], $fPin, $cText, (Rect ($mx + 10) ($y - 34) ($mw - 30) 30), $sfRight)
  $g.DrawString($leftCn[$i], $fCn, $cGray, (Rect ($mx + 10) ($y + 2) ($mw - 30) 26), $sfRight)

  $g.DrawString($rightPins[$i], $fPin, $cText, (Rect ($rightX + 20) ($y - 34) ($ew - 30) 30), $sfLeft)
  $g.DrawString($rightCn[$i], $fCn, $cGray, (Rect ($rightX + 20) ($y + 2) ($ew - 30) 26), $sfLeft)
}

# ---------- 底部说明 ----------
$notes = @(
  "① 供电必须走 3.3V；不要图省事接 5V（GY-521 板载稳压虽能吃 5V，但 3.3V 噪声更小、读数更稳）",
  "② ESP32-S3 / ESP32-C3 默认 SDA=GPIO8、SCL=GPIO9；经典 ESP32（DevKit）默认 SDA=GPIO21、SCL=GPIO22",
  "③ 用 S3 才能做 HID 键盘；C3 的 USB 只能当串口，做不了键盘设备",
  "④ I2C 线越短越好（< 20cm）；杜邦线接触不良的典型症状是串口打印 mpu:0",
  "⑤ 本图为示意图，引脚排列不代表实物位置，接线以板子丝印为准"
)
$ny = 900
foreach ($n in $notes) {
  $g.DrawString($n, $fSub, $cText, (Rect 120 $ny 1360 34), $sfLeft)
  $ny += 46
}

$out = "C:\Users\Ander\Doubao\chats\2026-11-10\new-chat\display-auto-rotate\接线图-MPU6050-ESP32.png"
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Output $out
