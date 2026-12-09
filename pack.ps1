#Requires -Version 5.1
<#
.SYNOPSIS
  Build a clean release archive at ..\token-diet-v1.2.0.zip.
#>

$ErrorActionPreference = 'Stop'

$Version = '1.2.0'
$PackageName = 'token-diet'
$SourceDir = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$ParentDir = Split-Path -Parent $SourceDir
$ZipPath = Join-Path $ParentDir "$PackageName-v$Version.zip"

$ExcludedDirs = @('__pycache__', '.git')
$ExcludedFiles = @('.DS_Store')
$ExcludedExts = @('.pyc', '.zip')

function Test-Excluded {
    param([string]$RelativePath)
    $parts = $RelativePath -split '[\\/]'
    foreach ($part in $parts) {
        if ($ExcludedDirs -contains $part) { return $true }
    }
    $leaf = $parts[-1]
    if ($ExcludedFiles -contains $leaf) { return $true }
    $ext = [System.IO.Path]::GetExtension($leaf).ToLowerInvariant()
    if ($ExcludedExts -contains $ext) { return $true }
    return $false
}

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

if (Test-Path -LiteralPath $ZipPath) {
    Remove-Item -LiteralPath $ZipPath -Force
}

$files = Get-ChildItem -LiteralPath $SourceDir -Recurse -File -Force | Sort-Object FullName
$count = 0

$zip = [System.IO.Compression.ZipFile]::Open($ZipPath, [System.IO.Compression.ZipArchiveMode]::Create)
try {
    foreach ($file in $files) {
        $rel = $file.FullName.Substring($SourceDir.Length).TrimStart('\', '/')
        if (Test-Excluded -RelativePath $rel) { continue }
        $entryName = "$PackageName/$($rel -replace '\\', '/')"
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
            $zip,
            $file.FullName,
            $entryName,
            [System.IO.Compression.CompressionLevel]::Optimal
        ) | Out-Null
        $count++
    }
} finally {
    $zip.Dispose()
}

$sizeKb = [Math]::Round((Get-Item -LiteralPath $ZipPath).Length / 1KB, 1)
Write-Host "Packed $count files -> $ZipPath ($sizeKb KB)"
