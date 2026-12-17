#Requires -Version 5.1
<#
.SYNOPSIS
  一键构建灵枢 Windows 桌面端：PyInstaller onedir + 便携 zip +（可选）Inno Setup 安装包。

.DESCRIPTION
  在仓库根目录执行：
    powershell -ExecutionPolicy Bypass -File packaging\windows\build_windows.ps1

  产物：
    dist\Lingshu\Lingshu.exe
    dist\Lingshu-<version>-windows-x64-portable.zip
    dist\Lingshu-Setup-<version>-x64.exe   （若找到 ISCC.exe）
#>
[CmdletBinding()]
param(
    [string]$Version = "",
    [switch]$SkipInstallDeps,
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RepoRoot

function Get-AppVersion {
    param([string]$Override)
    if ($Override) { return $Override.TrimStart("v", "V") }
    $pyproject = Join-Path $RepoRoot "pyproject.toml"
    $text = Get-Content -LiteralPath $pyproject -Raw -Encoding UTF8
    if ($text -match 'version\s*=\s*"([^"]+)"') {
        return $Matches[1]
    }
    throw "无法从 pyproject.toml 解析 version"
}

function Find-ISCC {
    $candidates = @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles}\Inno Setup 6\ISCC.exe",
        "${env:LOCALAPPDATA}\Programs\Inno Setup 6\ISCC.exe"
    )
    foreach ($p in $candidates) {
        if ($p -and (Test-Path -LiteralPath $p)) { return $p }
    }
    $cmd = Get-Command iscc -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $cmd = Get-Command ISCC -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

$AppVersion = Get-AppVersion -Override $Version
Write-Host "==> 灵枢 Windows 构建  version=$AppVersion" -ForegroundColor Cyan

if (-not $SkipInstallDeps) {
    Write-Host "==> 安装打包依赖（.[desktop] + pyinstaller）"
    python -m pip install -U pip
    python -m pip install ".[desktop]" "pyinstaller>=6.0"
}

$Spec = Join-Path $RepoRoot "packaging\windows\lingshu.spec"
$DistDir = Join-Path $RepoRoot "dist"
$BuildDir = Join-Path $RepoRoot "build"
$AppDir = Join-Path $DistDir "Lingshu"
$ExePath = Join-Path $AppDir "Lingshu.exe"

Write-Host "==> PyInstaller onedir"
if (Test-Path -LiteralPath $AppDir) {
    Remove-Item -LiteralPath $AppDir -Recurse -Force
}
python -m PyInstaller --noconfirm --clean --distpath $DistDir --workpath $BuildDir $Spec

if (-not (Test-Path -LiteralPath $ExePath)) {
    throw "构建失败：未找到 $ExePath"
}

Write-Host "==> 基础校验 Lingshu.exe"
$item = Get-Item -LiteralPath $ExePath
if ($item.Length -lt 100KB) {
    throw "Lingshu.exe 过小，可能未正确打包：$($item.Length) bytes"
}
Write-Host ("    OK  size={0:N0} bytes" -f $item.Length)

$PortableZip = Join-Path $DistDir ("Lingshu-{0}-windows-x64-portable.zip" -f $AppVersion)
Write-Host "==> 便携包 $PortableZip"
if (Test-Path -LiteralPath $PortableZip) {
    Remove-Item -LiteralPath $PortableZip -Force
}
Compress-Archive -Path (Join-Path $AppDir "*") -DestinationPath $PortableZip -CompressionLevel Optimal

$InstallerPath = Join-Path $DistDir ("Lingshu-Setup-{0}-x64.exe" -f $AppVersion)
if (-not $SkipInstaller) {
    $iscc = Find-ISCC
    if ($iscc) {
        Write-Host "==> Inno Setup: $iscc"
        $Iss = Join-Path $RepoRoot "packaging\windows\lingshu.iss"
        & $iscc "/DMyAppVersion=$AppVersion" $Iss
        if (-not (Test-Path -LiteralPath $InstallerPath)) {
            throw "安装包未生成：$InstallerPath"
        }
        Write-Host "    OK  $InstallerPath"
    }
    else {
        Write-Warning "未找到 ISCC.exe，跳过安装包。可安装 Inno Setup 6 后重试。"
    }
}
else {
    Write-Host "==> 跳过 Inno Setup（-SkipInstaller）"
}

Write-Host ""
Write-Host "构建完成：" -ForegroundColor Green
Write-Host "  $ExePath"
Write-Host "  $PortableZip"
if (Test-Path -LiteralPath $InstallerPath) {
    Write-Host "  $InstallerPath"
}
