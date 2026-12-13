param(
    [string]$OutputPath = (Join-Path $PSScriptRoot "mt5_history_exporter.ico")
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing

function New-RoundedRectanglePath([float]$X, [float]$Y, [float]$Width, [float]$Height, [float]$Radius) {
    $path = New-Object System.Drawing.Drawing2D.GraphicsPath
    $diameter = $Radius * 2
    $path.AddArc($X, $Y, $diameter, $diameter, 180, 90)
    $path.AddArc($X + $Width - $diameter, $Y, $diameter, $diameter, 270, 90)
    $path.AddArc($X + $Width - $diameter, $Y + $Height - $diameter, $diameter, $diameter, 0, 90)
    $path.AddArc($X, $Y + $Height - $diameter, $diameter, $diameter, 90, 90)
    $path.CloseFigure()
    return $path
}

$base = New-Object System.Drawing.Bitmap(256, 256, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
$g = [System.Drawing.Graphics]::FromImage($base)
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$g.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
$g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality

try {
    $g.Clear([System.Drawing.Color]::FromArgb(5, 13, 28))

    $card = New-RoundedRectanglePath 5 5 246 246 28
    $bg = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
        (New-Object System.Drawing.Rectangle(5, 5, 246, 246)),
        [System.Drawing.Color]::FromArgb(15, 43, 76),
        [System.Drawing.Color]::FromArgb(3, 10, 23),
        45
    )
    $g.FillPath($bg, $card)
    $bg.Dispose()

    $outerPen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(0, 190, 255), 4)
    $g.DrawPath($outerPen, $card)
    $outerPen.Dispose()
    $card.Dispose()

    # Subtle chart grid.
    $gridPen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(38, 40, 118, 166), 1)
    foreach ($y in @(48, 78, 108, 138)) { $g.DrawLine($gridPen, 25, $y, 231, $y) }
    foreach ($x in @(45, 85, 125, 165, 205)) { $g.DrawLine($gridPen, $x, 30, $x, 151) }
    $gridPen.Dispose()

    # Candlesticks rising across the chart.
    $candles = @(
        @(34, 112, 132, 0), @(52, 98, 124, 1), @(70, 88, 117, 0),
        @(88, 76, 108, 1), @(106, 81, 119, 0), @(124, 65, 99, 1),
        @(142, 56, 88, 1), @(160, 49, 80, 0), @(178, 39, 70, 1),
        @(196, 32, 61, 1), @(214, 27, 55, 1)
    )
    $green = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(0, 224, 137))
    $red = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(242, 82, 91))
    $wickGreen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(0, 224, 137), 2)
    $wickRed = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(242, 82, 91), 2)
    foreach ($c in $candles) {
        $x = [int]$c[0]; $top = [int]$c[1]; $bottom = [int]$c[2]
        $isUp = ([int]$c[3] -eq 1)
        $brush = if ($isUp) { $green } else { $red }
        $pen = if ($isUp) { $wickGreen } else { $wickRed }
        $g.DrawLine($pen, $x + 5, $top - 10, $x + 5, $bottom + 10)
        $g.FillRectangle($brush, $x, $top, 10, [Math]::Max(7, $bottom - $top))
    }
    $green.Dispose(); $red.Dispose(); $wickGreen.Dispose(); $wickRed.Dispose()

    # Large metallic MT5 wordmark.
    $font = New-Object System.Drawing.Font("Arial", 67, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
    $mtSize = $g.MeasureString("MT", $font)
    $fiveSize = $g.MeasureString("5", $font)
    $totalWidth = $mtSize.Width + $fiveSize.Width - 8
    $startX = (256 - $totalWidth) / 2
    $shadow = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(180, 0, 0, 0))
    $silver = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(238, 246, 255))
    $gold = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 190, 42))
    $g.DrawString("MT", $font, $shadow, $startX + 2, 112)
    $g.DrawString("5", $font, $shadow, $startX + $mtSize.Width - 6, 112)
    $g.DrawString("MT", $font, $silver, $startX, 109)
    $g.DrawString("5", $font, $gold, $startX + $mtSize.Width - 6, 109)
    $font.Dispose(); $shadow.Dispose(); $silver.Dispose(); $gold.Dispose()

    # Export arrow and CSV document at the foot of the icon.
    $arrowPen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(0, 194, 255), 7)
    $arrowPen.StartCap = [System.Drawing.Drawing2D.LineCap]::Round
    $arrowPen.EndCap = [System.Drawing.Drawing2D.LineCap]::ArrowAnchor
    $g.DrawLine($arrowPen, 35, 205, 143, 205)
    $arrowPen.Dispose()

    $filePath = New-RoundedRectanglePath 163 177 59 57 7
    $fileFill = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(229, 241, 252))
    $g.FillPath($fileFill, $filePath)
    $filePen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(0, 183, 255), 2)
    $g.DrawPath($filePen, $filePath)
    $fileFill.Dispose(); $filePen.Dispose(); $filePath.Dispose()

    $csvFont = New-Object System.Drawing.Font("Arial", 15, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
    $csvBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(0, 105, 78))
    $g.DrawString("CSV", $csvFont, $csvBrush, 171, 194)
    $csvFont.Dispose(); $csvBrush.Dispose()
}
finally {
    $g.Dispose()
}

# Build a standards-compliant ICO containing independent PNG frames.
$sizes = @(16, 32, 48, 256)
$pngFrames = @()
foreach ($size in $sizes) {
    $frame = New-Object System.Drawing.Bitmap($size, $size, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $fg = [System.Drawing.Graphics]::FromImage($frame)
    $fg.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $fg.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $fg.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
    $fg.DrawImage($base, 0, 0, $size, $size)
    $memory = New-Object System.IO.MemoryStream
    $frame.Save($memory, [System.Drawing.Imaging.ImageFormat]::Png)
    $pngFrames += ,$memory.ToArray()
    $memory.Dispose(); $fg.Dispose(); $frame.Dispose()
}
$base.Dispose()

$count = $sizes.Count
$header = New-Object byte[] (6 + 16 * $count)
[BitConverter]::GetBytes([UInt16]1).CopyTo($header, 2)
[BitConverter]::GetBytes([UInt16]$count).CopyTo($header, 4)
$offset = $header.Length
for ($i = 0; $i -lt $count; $i++) {
    $entry = 6 + (16 * $i)
    $size = [int]$sizes[$i]
    $header[$entry] = if ($size -eq 256) { 0 } else { [byte]$size }
    $header[$entry + 1] = if ($size -eq 256) { 0 } else { [byte]$size }
    $header[$entry + 2] = 0
    $header[$entry + 3] = 0
    [BitConverter]::GetBytes([UInt16]1).CopyTo($header, $entry + 4)
    [BitConverter]::GetBytes([UInt16]32).CopyTo($header, $entry + 6)
    [BitConverter]::GetBytes([UInt32]$pngFrames[$i].Length).CopyTo($header, $entry + 8)
    [BitConverter]::GetBytes([UInt32]$offset).CopyTo($header, $entry + 12)
    $offset += $pngFrames[$i].Length
}
$stream = New-Object System.IO.MemoryStream
$stream.Write($header, 0, $header.Length)
foreach ($frame in $pngFrames) { $stream.Write($frame, 0, $frame.Length) }
[System.IO.File]::WriteAllBytes($OutputPath, $stream.ToArray())
$stream.Dispose()

Write-Host "Generated valid MT5 History Exporter icon: $OutputPath"
