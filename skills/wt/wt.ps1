#Requires -Version 7.0

<#
.SYNOPSIS
    Git worktree and Windows Terminal tab manager (backend for the wt skill).
.DESCRIPTION
    Dispatches list, doctor, open, new and rm subcommands and emits exactly one
    JSON document on stdout for the model parser. See SKILL.md for the protocol.
.EXAMPLE
    pwsh -NoProfile -File wt.ps1 list
.EXAMPLE
    pwsh -NoProfile -File wt.ps1 new -Branch feat/x -Template '..\{repo}-{slug}'
#>

[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Cmd = 'list',
    [string]$Path,
    [string]$Branch,
    [string]$Base,
    [string]$Template,
    [string]$Title,
    [string]$Color,
    [string]$ProfileName,
    [switch]$Claude,
    [switch]$Force,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'

$script:ColorMap = @{
    feature = '#0C789D'
    fix     = '#C50F1F'
    hotfix  = '#C50F1F'
    chore   = '#6B6B6B'
    docs    = '#6B6B6B'
}

function Out-Json {
    param($Payload)
    ConvertTo-Json -InputObject $Payload -Depth 8
}

function Write-Failure {
    param([string]$Operation, [string]$Message, $Detail = $null)
    $payload = [ordered]@{ ok = $false; cmd = $Operation; error = $Message }
    if ($Detail) {
        foreach ($key in $Detail.Keys) { $payload[$key] = $Detail[$key] }
    }
    Out-Json $payload
    exit 1
}

function Convert-WtPath {
    param([string]$Value)
    ($Value -replace '/', '\').TrimEnd('\')
}

function Test-WtPathEqual {
    param([string]$Left, [string]$Right)
    (Convert-WtPath $Left).ToLowerInvariant() -eq (Convert-WtPath $Right).ToLowerInvariant()
}

function Remove-WtSeparators {
    param([string]$Value)
    ($Value -replace '[;\x00-\x1f\x7f]', '').Trim()
}

function Invoke-Git {
    param([string]$WorkDir, [string[]]$GitArgs, [string]$Operation = 'list')
    $errFile = [IO.Path]::GetTempFileName()
    try {
        $stdout = if ($WorkDir) {
            & git -C $WorkDir @GitArgs 2>$errFile
        } else {
            & git @GitArgs 2>$errFile
        }
        $exitCode = $LASTEXITCODE
        $stderr = Get-Content -LiteralPath $errFile -Raw
        [pscustomobject]@{ exitCode = $exitCode; stdout = $stdout; stderr = $stderr }
    } finally {
        Remove-Item -LiteralPath $errFile -Force
    }
}

function Get-RepoContext {
    $topRaw = & git rev-parse --path-format=absolute --show-toplevel 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $topRaw) { return $null }
    $commonRaw = & git rev-parse --path-format=absolute --git-common-dir 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $commonRaw) { return $null }
    $commonDir = Convert-WtPath $commonRaw
    if ($commonDir -match '[\\/]\.git[\\/]modules[\\/]') { return $null }
    $mainRoot = Split-Path -Parent $commonDir
    [pscustomobject]@{
        currentRoot = (Convert-WtPath $topRaw)
        commonDir   = $commonDir
        mainRoot    = $mainRoot
        name        = (Split-Path -Leaf $mainRoot)
    }
}

function Get-Worktree {
    param($Context, [string]$Operation = 'list')
    $listing = Invoke-Git -GitArgs @('worktree', 'list', '--porcelain') -Operation $Operation
    if ($listing.exitCode -ne 0) {
        Write-Failure $Operation 'git worktree list failed' @{ gitStderr = if ($listing.stderr) { $listing.stderr.Trim() } else { $null } }
    }
    $parsed = [System.Collections.Generic.List[object]]::new()
    $current = $null
    $first = $true
    foreach ($line in $listing.stdout) {
        if ($line -match '^worktree (.+)$') {
            if ($current) { $parsed.Add($current) }
            $current = @{
                path   = (Convert-WtPath $Matches[1])
                branch = $null
                bare   = $false
                isMain = $first
            }
            $first = $false
            continue
        }
        if (-not $current) { continue }
        if ($line -match '^branch refs/heads/(.+)$') {
            $current.branch = $Matches[1]
        } elseif ($line -eq 'detached') {
            $current.branch = $null
        } elseif ($line -eq 'bare') {
            $current.bare = $true
        }
    }
    if ($current) { $parsed.Add($current) }

    $items = foreach ($entry in $parsed) {
        $dirty = $null
        if (-not $entry.bare) {
            $status = Invoke-Git -WorkDir $entry.path -GitArgs @('status', '--porcelain') -Operation $Operation
            if ($status.exitCode -eq 0) {
                $dirty = if ($status.stdout) { @($status.stdout).Count } else { 0 }
            }
        }
        [pscustomobject]@{
            name      = (Split-Path -Leaf $entry.path)
            branch    = $entry.branch
            path      = $entry.path
            dirty     = $dirty
            isCurrent = (Test-WtPathEqual $entry.path $Context.currentRoot)
            isMain    = $entry.isMain
            bare      = $entry.bare
        }
    }
    ,@($items | Sort-Object -Property name)  # comma operator: survive function-output unroll
}

function Get-PathTemplate {
    $result = Invoke-Git -GitArgs @('config', '--show-scope', '--get', 'wt.pathTemplate') -Operation 'new'
    if ($result.exitCode -ne 0 -or -not $result.stdout) { return $null }
    $line = @($result.stdout) | Select-Object -First 1
    $parts = $line -split '\s+', 2
    if ($parts.Count -lt 2) { return $null }
    [pscustomobject]@{ value = $parts[1]; scope = $parts[0] }
}

function Resolve-Slug {
    param([string]$BranchName)
    $BranchName -replace '/', '-'
}

function Resolve-NewTemplate {
    param($Context, $LinkedWorktrees)
    $configured = Get-PathTemplate
    if ($configured) {
        return @{ value = $configured.value; source = "config:$($configured.scope)"; state = 'configured' }
    }
    $linked = @($LinkedWorktrees)
    if ($linked.Count -gt 0) {
        $parents = @($linked | ForEach-Object { Split-Path -Parent $_.path } | Select-Object -Unique)
        $mainParent = Split-Path -Parent $Context.mainRoot
        if ($parents.Count -eq 1) {
            if (Test-WtPathEqual $parents[0] $mainParent) {
                return @{ value = '..\{repo}-{slug}'; source = 'inferred'; state = 'inferred' }
            }
            return @{ value = "$($parents[0])\{slug}"; source = 'inferred'; state = 'inferred' }
        }
        return @{ value = '..\{repo}-{slug}'; source = 'default'; state = 'mixedParents' }
    }
    return @{ value = '..\{repo}-{slug}'; source = 'default'; state = 'firstRun' }
}

function Expand-TemplatePath {
    param([string]$Template, $Context, [string]$Slug)
    $expanded = $Template.Replace('{repo}', $Context.name).Replace('{slug}', $Slug)
    if ($expanded -match '^([A-Za-z]:[\\/]|\\\\|/)') {
        [IO.Path]::GetFullPath($expanded)
    } else {
        [IO.Path]::GetFullPath((Join-Path $Context.mainRoot $expanded))
    }
}

function Read-WtSettingsCandidates {
    $paths = @(
        (Join-Path $env:LOCALAPPDATA 'Packages\Microsoft.WindowsTerminal_8wekyb3d8bbwe\LocalState\settings.json'),
        (Join-Path $env:LOCALAPPDATA 'Packages\Microsoft.WindowsTerminalPreview_8wekyb3d8bbwe\LocalState\settings.json')
    )
    foreach ($settingsPath in $paths) {
        if (-not (Test-Path -LiteralPath $settingsPath)) {
            [pscustomobject]@{ path = $settingsPath; exists = $false; json = $null }
            continue
        }
        try {
            $json = Get-Content -LiteralPath $settingsPath -Raw -Encoding utf8 | ConvertFrom-Json
        } catch {
            $json = $null
        }
        [pscustomobject]@{ path = $settingsPath; exists = $true; json = $json }
    }
}

function Get-WtProfileList {
    param($SettingsJson)
    if (-not $SettingsJson) { return @() }
    $raw = $SettingsJson.profiles
    if ($raw -is [array]) { return @($raw) }
    if ($raw -and $raw.PSObject.Properties['list']) { return @($raw.list) }
    if ($raw -is [System.Management.Automation.PSCustomObject]) {
        return @($raw.PSObject.Properties | ForEach-Object { $_.Value })
    }
    return @()
}

function Convert-ToNormalizedGuid {
    param([string]$Value)
    $Value.Trim('{', '}').ToLowerInvariant()
}

function Test-PwshProfile {
    param($WtProfile)
    ([string]$WtProfile.commandline) -match 'pwsh' -or ([string]$WtProfile.source) -match 'PowershellCore'
}

function Get-PwshProfileResolution {
    param([string]$ExplicitProfile)
    if ($ExplicitProfile) {
        return [pscustomobject]@{ name = $ExplicitProfile; source = 'explicit' }
    }
    foreach ($candidate in Read-WtSettingsCandidates) {
        if (-not $candidate.exists -or -not $candidate.json) { continue }
        $list = Get-WtProfileList $candidate.json
        $defaultGuid = $candidate.json.defaultProfile
        if ($defaultGuid) {
            $match = $list | Where-Object { (Convert-ToNormalizedGuid "$($_.guid)") -eq (Convert-ToNormalizedGuid "$defaultGuid") } | Select-Object -First 1
            if ($match -and (Test-PwshProfile $match)) {
                $raw = if ([string]$match.name) { [string]$match.name } else { [string]$match.guid }
                return [pscustomobject]@{ name = (Remove-WtSeparators -Value $raw); source = 'defaultProfile' }
            }
        }
        $firstPwsh = $list | Where-Object { Test-PwshProfile $_ } | Select-Object -First 1
        if ($firstPwsh) {
            $raw = if ([string]$firstPwsh.name) { [string]$firstPwsh.name } else { [string]$firstPwsh.guid }
            return [pscustomobject]@{ name = (Remove-WtSeparators -Value $raw); source = 'firstPwshInList' }
        }
    }
    return $null
}

function Get-AutoColor {
    param([string]$BranchName)
    if (-not $BranchName) { return $null }
    $prefix = ($BranchName -split '/')[0].ToLowerInvariant()
    if ($script:ColorMap.ContainsKey($prefix)) { return $script:ColorMap[$prefix] }
    return $null
}

function Resolve-Title {
    param([string]$Requested, [string]$BranchName, [string]$FallbackLeaf)
    $chosen = $Requested
    if (-not $chosen) {
        $chosen = if ($BranchName) { Resolve-Slug -BranchName $BranchName } else { $FallbackLeaf }
    }
    Remove-WtSeparators -Value $chosen
}

function Resolve-Color {
    param([string]$Requested, [string]$BranchName)
    if ($Requested) {
        if ($Requested -eq 'off') { return $null }
        if ($Requested -eq 'auto') { return (Get-AutoColor -BranchName $BranchName) }
        if ($Requested -notmatch '^#[0-9A-Fa-f]{6}$') {
            Write-Failure 'open' "invalid color '$Requested': expected #RRGGBB, auto, or off"
        }
        return $Requested
    }
    Get-AutoColor -BranchName $BranchName
}

function Invoke-OpenWorktree {
    param([string]$TargetPath, [string]$TitleOverride, [string]$ColorOverride, [string]$ProfileOverride, [switch]$LaunchClaude, [switch]$WhatIfOnly)
    if (-not (Test-Path -LiteralPath $TargetPath)) {
        Write-Failure 'open' "path not found: $TargetPath"
    }
    $branchName = & git -C $TargetPath branch --show-current 2>$null
    if ($LASTEXITCODE -ne 0) { $branchName = $null }
    $leaf = Split-Path -Leaf (Convert-WtPath $TargetPath)
    $title = Resolve-Title -Requested $TitleOverride -BranchName $branchName -FallbackLeaf $leaf
    $color = Resolve-Color -Requested $ColorOverride -BranchName $branchName
    $resolvedProfile = Get-PwshProfileResolution -ExplicitProfile $ProfileOverride

    $wtArgs = [System.Collections.Generic.List[string]]::new()
    $wtArgs.AddRange([string[]]@('-w', '0', 'nt', '--reloadEnvironment', '-d', $TargetPath))
    if ($resolvedProfile) { $wtArgs.AddRange([string[]]@('-p', $resolvedProfile.name)) }
    $wtArgs.AddRange([string[]]@('--title', $title))
    if ($color) { $wtArgs.AddRange([string[]]@('--tabColor', $color)) }
    $pwshCommand = Get-Command pwsh -ErrorAction SilentlyContinue
    if (-not $pwshCommand) {
        Write-Failure 'open' 'pwsh executable not found on PATH (PowerShell 7 required)'
    }
    $commandline = $null
    if ($LaunchClaude) {
        $commandline = "$($pwshCommand.Source) -NoExit -NoLogo -Command claude"
        $wtArgs.AddRange([string[]]@($pwshCommand.Source, '-NoExit', '-NoLogo', '-Command', 'claude'))
    } elseif (-not $resolvedProfile) {
        $commandline = "$($pwshCommand.Source) -NoExit -NoLogo"
        $wtArgs.AddRange([string[]]@($pwshCommand.Source, '-NoExit', '-NoLogo'))
    }

    $plan = [ordered]@{
        path          = $TargetPath
        title         = $title
        color         = $color
        profile       = if ($resolvedProfile) { $resolvedProfile.name } else { $null }
        profileSource = if ($resolvedProfile) { $resolvedProfile.source } else { 'commandlineFallback' }
        commandline   = $commandline
        wtArgs        = @($wtArgs)
    }

    if ($WhatIfOnly) {
        return @{ plan = $plan; dryRun = $true }
    }
    if (-not (Get-Command wt -ErrorAction SilentlyContinue)) {
        Write-Failure 'open' 'wt executable not found on PATH (Windows Terminal required)'
    }
    $argArray = $wtArgs.ToArray()
    & wt @argArray
    @{ plan = $plan; dryRun = $false; wtExitCode = $LASTEXITCODE }
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Failure $Cmd 'git executable not found on PATH'
}
if ($Cmd -eq 'ls') { $Cmd = 'list' }

try { switch ($Cmd) {
    'list' {
        $ctx = Get-RepoContext
        if (-not $ctx) { Write-Failure 'list' 'not inside a supported git repository (bare repos and submodules are not supported)' }
        Out-Json ([pscustomobject]@{
            ok           = $true
            cmd          = 'list'
            repo         = $ctx
            worktrees    = (Get-Worktree -Context $ctx -Operation 'list')
            pathTemplate = (Get-PathTemplate)
        })
    }
    'doctor' {
        $wtCommand = Get-Command wt -ErrorAction SilentlyContinue
        $appx = @(Get-AppxPackage Microsoft.WindowsTerminal* -ErrorAction SilentlyContinue | ForEach-Object {
            [pscustomobject]@{ name = $_.Name; version = $_.Version }
        })
        $settingsInfos = foreach ($candidate in Read-WtSettingsCandidates) {
            $count = $null
            $defaultProfile = $null
            if ($candidate.json) {
                $count = (Get-WtProfileList $candidate.json).Count
                $defaultProfile = $candidate.json.defaultProfile
            }
            [pscustomobject]@{
                path           = $candidate.path
                exists         = $candidate.exists
                parseOk        = [bool]$candidate.json
                defaultProfile = $defaultProfile
                profileCount   = $count
            }
        }
        $pwshCommand = Get-Command pwsh -ErrorAction SilentlyContinue
        $ctx = Get-RepoContext
        $templateInfo = if ($ctx) { Get-PathTemplate } else { $null }
        Out-Json ([pscustomobject]@{
            ok                = $true
            cmd               = 'doctor'
            git               = [pscustomobject]@{ version = (& git --version 2>$null) }
            wt                = [pscustomobject]@{
                onPath   = [bool]$wtCommand
                source   = if ($wtCommand) { $wtCommand.Source } else { $null }
                packages = $appx
            }
            settings          = @($settingsInfos)
            pwsh              = [pscustomobject]@{
                path    = if ($pwshCommand) { $pwshCommand.Source } else { $null }
                version = $PSVersionTable.PSVersion.ToString()
            }
            profileResolution = (Get-PwshProfileResolution -ExplicitProfile $ProfileName)
            repo              = $ctx
            pathTemplate      = $templateInfo
        })
    }
    'open' {
        if (-not $Path) {
            Write-Failure 'open' 'path required: the model resolves fuzzy match to an exact worktree path first'
        }
        $result = Invoke-OpenWorktree -TargetPath $Path -TitleOverride $Title -ColorOverride $Color -ProfileOverride $ProfileName -LaunchClaude:$Claude -WhatIfOnly:$DryRun
        $payload = [ordered]@{ ok = $true; cmd = 'open' }
        foreach ($key in $result.plan.Keys) { $payload[$key] = $result.plan[$key] }
        if ($result.dryRun) {
            $payload['dryRun'] = $true
        } else {
            $payload['wtExitCode'] = $result.wtExitCode
            $payload['ok'] = ($result.wtExitCode -eq 0)
        }
        Out-Json $payload
    }
    'new' {
        if (-not $Branch) { Write-Failure 'new' 'branch required' }
        if ($Branch.StartsWith('-')) { Write-Failure 'new' "invalid branch name: must not start with '-'" }
        $ctx = Get-RepoContext
        if (-not $ctx) { Write-Failure 'new' 'not inside a supported git repository (bare repos and submodules are not supported)' }
        $all = Get-Worktree -Context $ctx -Operation 'new'
        $linked = @($all | Where-Object { -not $_.isMain })

        if ($Path) {
            $resolved = $null
            $target = [IO.Path]::GetFullPath($Path)
        } else {
            if ($Template) {
                $resolved = @{ value = $Template; source = 'user'; state = 'userSpecified' }
            } else {
                $resolved = Resolve-NewTemplate -Context $ctx -LinkedWorktrees $linked
                if ($resolved.state -in @('firstRun', 'mixedParents')) {
                    $examplePath = Expand-TemplatePath -Template $resolved.value -Context $ctx -Slug (Resolve-Slug -BranchName $Branch)
                    Write-Failure 'new' "worktree location requires user decision ($($resolved.state))" @{
                        state               = $resolved.state
                        recommendedTemplate = $resolved.value
                        examplePath         = $examplePath
                        hint                = 'model asks the user, then re-invokes with -Template (persisted to config) or -Path (one-off location)'
                    }
                }
            }
            $slug = Resolve-Slug -BranchName $Branch
            $target = Expand-TemplatePath -Template $resolved.value -Context $ctx -Slug $slug
        }

        if (Test-Path -LiteralPath $target) {
            Write-Failure 'new' "target path already exists: $target" @{ hint = 'use open for an existing worktree'; worktrees = $all }
        }

        $addArgs = @('worktree', 'add', '-b', $Branch, $target)
        if ($Base) { $addArgs += $Base }
        $gitCommand = ('git ' + ($addArgs -join ' '))
        $plan = [ordered]@{
            branch     = $Branch
            base       = if ($Base) { $Base } else { $null }
            path       = $target
            slug       = if ($Path) { $null } else { $slug }
            template   = if ($resolved) { [pscustomobject]@{ value = $resolved.value; source = $resolved.source; state = $resolved.state } } else { $null }
            gitCommand = $gitCommand
        }
        if ($DryRun) {
            Out-Json ([pscustomobject]@{ ok = $true; cmd = 'new'; dryRun = $true; plan = $plan })
            return
        }

        $parent = Split-Path -Parent $target
        if (-not (Test-Path -LiteralPath $parent)) {
            New-Item -ItemType Directory -Path $parent -Force | Out-Null
        }
        $add = Invoke-Git -GitArgs $addArgs -Operation 'new'
        if ($add.exitCode -ne 0) {
            Write-Failure 'new' 'git worktree add failed' @{
                gitStderr   = if ($add.stderr) { $add.stderr.Trim() } else { $null }
                gitCommand  = $gitCommand
                gitExitCode = $add.exitCode
            }
        }

        $templateWritten = $false
        $configWriteError = $null
        if ($resolved) {
            $configPath = Join-Path $ctx.commonDir 'config'
            $configWrite = Invoke-Git -GitArgs @('config', '--file', $configPath, 'wt.pathTemplate', $resolved.value) -Operation 'new'
            $templateWritten = ($configWrite.exitCode -eq 0)
            $configWriteError = if ($configWrite.exitCode -ne 0 -and $configWrite.stderr) { $configWrite.stderr.Trim() } else { $null }
        }
        Out-Json ([pscustomobject]@{
            ok               = $true
            cmd              = 'new'
            branch           = $Branch
            base             = if ($Base) { $Base } else { $null }
            path             = $target
            slug             = if ($Path) { $null } else { $slug }
            template         = if ($resolved) { [pscustomobject]@{ value = $resolved.value; source = $resolved.source; state = $resolved.state } } else { $null }
            templateWritten  = $templateWritten
            configWriteError = $configWriteError
        })
    }
    'rm' {
        if (-not $Path) { Write-Failure 'rm' 'path required: the model resolves fuzzy match to an exact worktree path first' }
        $ctx = Get-RepoContext
        if (-not $ctx) { Write-Failure 'rm' 'not inside a supported git repository (bare repos and submodules are not supported)' }
        $all = Get-Worktree -Context $ctx -Operation 'rm'
        $match = $all | Where-Object { Test-WtPathEqual $_.path $Path } | Select-Object -First 1
        if (-not $match) {
            Write-Failure 'rm' "path is not a worktree of this repository: $Path" @{ worktrees = $all }
        }
        if ($match.isMain) {
            Write-Failure 'rm' 'the main working tree cannot be removed; remove a linked worktree instead'
        }
        $dirtyFiles = @()
        if (-not $match.bare) {
            $status = Invoke-Git -WorkDir $match.path -GitArgs @('status', '--porcelain') -Operation 'rm'
            if ($status.exitCode -eq 0 -and $status.stdout) { $dirtyFiles = @($status.stdout) }
        }
        if ($dirtyFiles.Count -gt 0 -and -not $Force) {
            Write-Failure 'rm' "worktree is dirty with $($dirtyFiles.Count) changes; pass Force to discard" @{ dirtyFiles = $dirtyFiles }
        }
        $removeArgs = @('worktree', 'remove', $match.path)
        if ($Force) { $removeArgs += '--force' }
        $gitCommand = ('git ' + ($removeArgs -join ' '))
        $plan = [ordered]@{
            path       = $match.path
            dirtyFiles = $dirtyFiles
            gitCommand = $gitCommand
            thenPrune  = $true
        }
        if ($DryRun) {
            Out-Json ([pscustomobject]@{ ok = $true; cmd = 'rm'; dryRun = $true; plan = $plan })
            return
        }
        $remove = Invoke-Git -GitArgs $removeArgs -Operation 'rm'
        if ($remove.exitCode -ne 0) {
            Write-Failure 'rm' 'git worktree remove failed' @{
                gitStderr   = if ($remove.stderr) { $remove.stderr.Trim() } else { $null }
                gitExitCode = $remove.exitCode
                hint        = 'a shell parked inside the worktree locks its directory on Windows; close the tab and retry'
            }
        }
        $prune = Invoke-Git -GitArgs @('worktree', 'prune') -Operation 'rm'
        $pruneOk = ($prune.exitCode -eq 0)
        Out-Json ([pscustomobject]@{
            ok           = $true
            cmd          = 'rm'
            path         = $match.path
            pruned       = $pruneOk
            pruneStderr  = if (-not $pruneOk -and $prune.stderr) { $prune.stderr.Trim() } else { $null }
            warning      = if (-not $pruneOk) { 'worktree removed but prune failed; run git worktree prune later' } else { $null }
            removedDirty = ($dirtyFiles.Count -gt 0)
        })
    }
    default {
        Write-Failure $Cmd "unknown command '$Cmd': expected list, doctor, open, new, rm"
    }
} } catch {
    $err = $_
    Write-Failure $Cmd ("unhandled error: " + $err.Exception.Message) @{ exceptionType = $err.Exception.GetType().Name }
}
