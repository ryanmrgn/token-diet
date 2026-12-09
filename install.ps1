#Requires -Version 5.1
<#
.SYNOPSIS
  Install or uninstall token-diet skill and slash commands for Claude Code, Antigravity CLI, and Cursor.
.EXAMPLE
  .\install.ps1
  .\install.ps1 -Target all -Scope global
  .\install.ps1 --target claude --scope project --project-dir C:\repo --dry-run
  .\install.ps1 -Target all -Scope project -ProjectDir C:\repo -Uninstall
#>

$ErrorActionPreference = 'Stop'

$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$SkillFiles = @(
    'SKILL.md',
    'scripts\_diet_common.py',
    'scripts\repo_map.py',
    'scripts\slice.py',
    'scripts\deps.py',
    'scripts\run_quiet.py',
    'scripts\diff_slim.py',
    'scripts\grep_slim.py',
    'scripts\budget.py',
    'scripts\handoff.py'
)
$CommandNames = @('lean', 'map', 'handoff')

function Show-Usage {
    @"
Usage:
  .\install.ps1                       Interactive mode
  .\install.ps1 [options]             Non-interactive mode

Options:
  -Target, --target <val>             claude | antigravity | cursor | all (default: all)
  -Scope, --scope <val>               global | project (default: global)
  -ProjectDir, --project-dir <path>   Project root when scope=project (default: .)
  -DryRun, --dry-run                  Print actions without modifying files
  -Uninstall, --uninstall             Remove installed skill and commands
  -Help, --help, -h                   Show this help
"@ | Write-Host
}

$Target = $null
$Scope = $null
$ProjectDir = $null
$DryRun = $false
$Uninstall = $false
$Interactive = ($args.Count -eq 0)

# Parse both PowerShell (-Flag) and GNU (--flag) CLI arguments
$i = 0
while ($i -lt $args.Count) {
    $raw = [string]$args[$i]
    $key = $raw
    $val = $null
    if ($raw -match '^(--?[A-Za-z0-9-]+)=(.*)$') {
        $key = $Matches[1]
        $val = $Matches[2]
    }
    $norm = $key.ToLowerInvariant()

    switch ($norm) {
        { $_ -in @('-h', '-help', '--help') } {
            Show-Usage
            exit 0
        }
        { $_ -in @('-target', '--target') } {
            if ($null -eq $val) {
                $i++
                if ($i -ge $args.Count) { throw "Missing value for $key" }
                $val = [string]$args[$i]
            }
            $Target = $val.ToLowerInvariant()
        }
        { $_ -in @('-scope', '--scope') } {
            if ($null -eq $val) {
                $i++
                if ($i -ge $args.Count) { throw "Missing value for $key" }
                $val = [string]$args[$i]
            }
            $Scope = $val.ToLowerInvariant()
        }
        { $_ -in @('-projectdir', '-project-dir', '--project-dir') } {
            if ($null -eq $val) {
                $i++
                if ($i -ge $args.Count) { throw "Missing value for $key" }
                $val = [string]$args[$i]
            }
            $ProjectDir = $val
        }
        { $_ -in @('-dryrun', '-dry-run', '--dry-run') } {
            $DryRun = $true
        }
        { $_ -in @('-uninstall', '--uninstall') } {
            $Uninstall = $true
        }
        default {
            throw "Unknown argument: $raw (use --help for usage)"
        }
    }
    $i++
}

if ($Interactive) {
    Write-Host "token-diet v1.3.0 installer"
    Write-Host "Select target: [1] claude  [2] antigravity  [3] cursor  [4] all (default: 4)"
    $tChoice = Read-Host "Target"
    switch ($tChoice.Trim().ToLowerInvariant()) {
        '1'           { $Target = 'claude' }
        'claude'      { $Target = 'claude' }
        '2'           { $Target = 'antigravity' }
        'antigravity' { $Target = 'antigravity' }
        '3'           { $Target = 'cursor' }
        'cursor'      { $Target = 'cursor' }
        ''            { $Target = 'all' }
        '4'           { $Target = 'all' }
        'all'         { $Target = 'all' }
        default       { throw "Invalid target selection: $tChoice" }
    }

    Write-Host "Select scope: [1] global  [2] project (default: 1)"
    $sChoice = Read-Host "Scope"
    switch ($sChoice.Trim().ToLowerInvariant()) {
        ''        { $Scope = 'global' }
        '1'       { $Scope = 'global' }
        'global'  { $Scope = 'global' }
        '2'       { $Scope = 'project' }
        'project' { $Scope = 'project' }
        default   { throw "Invalid scope selection: $sChoice" }
    }

    if ($Scope -eq 'project') {
        $pInput = Read-Host "Project directory (default: .)"
        $ProjectDir = if ([string]::IsNullOrWhiteSpace($pInput)) { '.' } else { $pInput.Trim() }
    }

    Write-Host "Action: [1] install  [2] uninstall (default: 1)"
    $aChoice = Read-Host "Action"
    switch ($aChoice.Trim().ToLowerInvariant()) {
        ''          { $Uninstall = $false }
        '1'         { $Uninstall = $false }
        'install'   { $Uninstall = $false }
        '2'         { $Uninstall = $true }
        'uninstall' { $Uninstall = $true }
        default     { throw "Invalid action selection: $aChoice" }
    }
}

if ([string]::IsNullOrEmpty($Target)) { $Target = 'all' }
if ([string]::IsNullOrEmpty($Scope)) { $Scope = 'global' }
if ([string]::IsNullOrEmpty($ProjectDir)) { $ProjectDir = '.' }

if ($Target -notin @('claude', 'antigravity', 'cursor', 'all')) {
    throw "Invalid target '$Target'. Expected: claude | antigravity | cursor | all"
}
if ($Scope -notin @('global', 'project')) {
    throw "Invalid scope '$Scope'. Expected: global | project"
}

$Targets = if ($Target -eq 'all') { @('claude', 'antigravity', 'cursor') } else { @($Target) }
$HomeDir = $HOME
if ([string]::IsNullOrEmpty($HomeDir)) { $HomeDir = $env:USERPROFILE }

$ResolvedProjectDir = $null
if ($Scope -eq 'project') {
    if (-not (Test-Path -LiteralPath $ProjectDir)) {
        if ($DryRun) {
            $ResolvedProjectDir = [System.IO.Path]::GetFullPath($ProjectDir)
        } else {
            throw "Project directory does not exist: $ProjectDir"
        }
    } else {
        $ResolvedProjectDir = (Resolve-Path -LiteralPath $ProjectDir).Path
    }
}

function Get-TargetPaths {
    param([string]$Agent, [string]$InstallScope)
    if ($InstallScope -eq 'global') {
        switch ($Agent) {
            'claude'      { $base = Join-Path $HomeDir '.claude' }
            'antigravity' { $base = Join-Path (Join-Path $HomeDir '.gemini') 'config' }
            'cursor'      { $base = Join-Path $HomeDir '.cursor' }
        }
    } else {
        switch ($Agent) {
            'claude'      { $base = Join-Path $ResolvedProjectDir '.claude' }
            'antigravity' { $base = Join-Path $ResolvedProjectDir '.agents' }
            'cursor'      { $base = Join-Path $ResolvedProjectDir '.cursor' }
        }
    }

    return @{
        Base        = $base
        SkillDir    = Join-Path (Join-Path $base 'skills') 'token-diet'
        SkillsRoot  = Join-Path $base 'skills'
        CommandsDir = Join-Path $base 'commands'
        UseSkillCmd = ($Agent -eq 'antigravity')
    }
}

function Copy-ItemSafe {
    param([string]$Src, [string]$Dst)
    if ($DryRun) {
        Write-Host "[DRY-RUN] COPY $Src -> $Dst"
        return
    }
    $parent = Split-Path -Parent $Dst
    if (-not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    Copy-Item -LiteralPath $Src -Destination $Dst -Force
    Write-Host "[INSTALL] $Dst"
}

function Remove-PathSafe {
    param([string]$PathToRemove)
    if (-not (Test-Path -LiteralPath $PathToRemove)) {
        Write-Host "[SKIP] Not present: $PathToRemove"
        return
    }
    if ($DryRun) {
        Write-Host "[DRY-RUN] REMOVE $PathToRemove"
        return
    }
    Remove-Item -LiteralPath $PathToRemove -Recurse -Force
    Write-Host "[REMOVE] $PathToRemove"
}

foreach ($agent in $Targets) {
    $paths = Get-TargetPaths -Agent $agent -InstallScope $Scope
    Write-Host "==> $agent ($Scope)"

    if ($Uninstall) {
        Remove-PathSafe -PathToRemove $paths.SkillDir
        foreach ($cmd in $CommandNames) {
            if ($paths.UseSkillCmd) {
                Remove-PathSafe -PathToRemove (Join-Path $paths.SkillsRoot $cmd)
            } else {
                Remove-PathSafe -PathToRemove (Join-Path $paths.CommandsDir "$cmd.md")
            }
        }
    } else {
        foreach ($rel in $SkillFiles) {
            $src = Join-Path $ScriptRoot $rel
            $dst = Join-Path $paths.SkillDir $rel
            Copy-ItemSafe -Src $src -Dst $dst
        }
        foreach ($cmd in $CommandNames) {
            $src = Join-Path (Join-Path $ScriptRoot 'commands') "$cmd.md"
            if ($paths.UseSkillCmd) {
                $dst = Join-Path (Join-Path $paths.SkillsRoot $cmd) 'SKILL.md'
            } else {
                $dst = Join-Path $paths.CommandsDir "$cmd.md"
            }
            Copy-ItemSafe -Src $src -Dst $dst
        }
    }
}

if ($DryRun) {
    Write-Host "Dry run complete. No files were modified."
} else {
    $verb = if ($Uninstall) { 'Uninstall' } else { 'Install' }
    Write-Host "$verb complete."
}
