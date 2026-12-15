param(
    [string]$OutputPath = (Join-Path $PSScriptRoot "mt5_history_exporter.ico")
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing

$masterPath = Join-Path $PSScriptRoot "mt5_history_exporter_icon_master.png"
if (-not (Test-Path -LiteralPath $masterPath)) {
    throw "Master icon image not found: $masterPath"
}

$source = [System.Drawing.Image]::FromFile($masterPath)
try {
    if ($source.Width -ne $source.Height) {
        throw "Master icon must be square. Found $($source.Width)x$($source.Height)."
    }

    $sizes = @(16, 32, 48, 256)
    $frames = New-Object System.Collections.Generic.List[byte[]]
    foreach ($size in $sizes) {
        $frame = New-Object System.Drawing.Bitmap($size, $size, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
        $graphics = [System.Drawing.Graphics]::FromImage($frame)
        try {
            $graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
            $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $graphics.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
            $graphics.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
            $graphics.DrawImage($source, 0, 0, $size, $size)

            $memory = New-Object System.IO.MemoryStream
            try {
                $frame.Save($memory, [System.Drawing.Imaging.ImageFormat]::Png)
                $frames.Add($memory.ToArray())
            }
            finally {
                $memory.Dispose()
            }
        }
        finally {
            $graphics.Dispose()
            $frame.Dispose()
        }
    }
}
finally {
    $source.Dispose()
}

$count = $sizes.Count
$header = New-Object byte[] (6 + 16 * $count)
[BitConverter]::GetBytes([UInt16]1).CopyTo($header, 2)
[BitConverter]::GetBytes([UInt16]$count).CopyTo($header, 4)
$offset = $header.Length

for ($i = 0; $i -lt $count; $i++) {
    $entryOffset = 6 + (16 * $i)
    $size = [int]$sizes[$i]
    $dimensionByte = if ($size -eq 256) { [byte]0 } else { [byte]$size }
    $header[$entryOffset] = $dimensionByte
    $header[$entryOffset + 1] = $dimensionByte
    $header[$entryOffset + 2] = 0
    $header[$entryOffset + 3] = 0
    [BitConverter]::GetBytes([UInt16]1).CopyTo($header, $entryOffset + 4)
    [BitConverter]::GetBytes([UInt16]32).CopyTo($header, $entryOffset + 6)
    [BitConverter]::GetBytes([UInt32]$frames[$i].Length).CopyTo($header, $entryOffset + 8)
    [BitConverter]::GetBytes([UInt32]$offset).CopyTo($header, $entryOffset + 12)
    $offset += $frames[$i].Length
}

$stream = New-Object System.IO.MemoryStream
try {
    $stream.Write($header, 0, $header.Length)
    foreach ($frameBytes in $frames) {
        $stream.Write($frameBytes, 0, $frameBytes.Length)
    }
    [System.IO.File]::WriteAllBytes($OutputPath, $stream.ToArray())
}
finally {
    $stream.Dispose()
}

Write-Host "Generated minimalist MT5 History Exporter icon: 16, 32, 48, 256 px"
