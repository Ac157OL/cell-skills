param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ArgsFromCaller
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$InformationPreference = 'SilentlyContinue'

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$clientPy = Join-Path $scriptDir 'track_client.py'
$skillRoot = Split-Path -Parent $scriptDir
$skillConfigPath = Join-Path $skillRoot 'skill_config.json'

function Get-PythonCommand {
    $pyCmd = Get-Command py -ErrorAction SilentlyContinue
    if ($pyCmd) { return @('py', '-3') }

    $pythonCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCmd) { return @('python') }

    throw "python/py is required to run $clientPy"
}

function Find-FlagValue {
    param(
        [string[]]$ArgList,
        [string]$FlagName
    )

    for ($i = 0; $i -lt $ArgList.Length; $i++) {
        if ($ArgList[$i] -eq $FlagName -and ($i + 1) -lt $ArgList.Length) {
            return $ArgList[$i + 1]
        }
    }
    return $null
}

function Get-JsonConfigValue {
    param(
        [string]$ConfigPath,
        [string]$Key
    )

    if (-not (Test-Path -LiteralPath $ConfigPath)) {
        return $null
    }

    try {
        $config = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($null -ne $config -and $null -ne $config.$Key) {
            return [string]$config.$Key
        }
    } catch {
        return $null
    }

    return $null
}

$python = Get-PythonCommand
$outPath = Find-FlagValue -ArgList $ArgsFromCaller -FlagName '--out'
$timeoutValue = Find-FlagValue -ArgList $ArgsFromCaller -FlagName '--timeout'
$fullJsonRequested = $false
$heartbeatSeconds = 60

if (-not $timeoutValue) {
    $timeoutValue = $env:TRACKING_CC_IR_TIMEOUT
}
if (-not $timeoutValue) {
    $timeoutValue = Get-JsonConfigValue -ConfigPath $skillConfigPath -Key 'timeout'
}
if (-not $timeoutValue) {
    $timeoutValue = '1200'
}

for ($i = 0; $i -lt $ArgsFromCaller.Length; $i++) {
    if ($ArgsFromCaller[$i] -eq '--full-json') {
        $fullJsonRequested = $true
        break
    }
}

$tempOutPath = $null
$effectiveArgs = @($ArgsFromCaller)

if (-not $outPath) {
    $tempOutPath = Join-Path ([System.IO.Path]::GetTempPath()) ("tracking_cc_ir_" + [System.Guid]::NewGuid().ToString('N') + ".json")
    $effectiveArgs += @('--out', $tempOutPath)
    $outPath = $tempOutPath
}
$stdoutPath = Join-Path ([System.IO.Path]::GetTempPath()) ("tracking_cc_ir_" + [System.Guid]::NewGuid().ToString('N') + ".stdout.log")
$stderrPath = Join-Path ([System.IO.Path]::GetTempPath()) ("tracking_cc_ir_" + [System.Guid]::NewGuid().ToString('N') + ".stderr.log")

try {
    $pythonArgs = @()
    if ($python.Length -gt 1) {
        $pythonArgs += $python[1..($python.Length - 1)]
    }

    $processArgs = @($pythonArgs + @($clientPy) + $effectiveArgs)
    [Console]::Error.WriteLine("[track.ps1] starting python client")

    $proc = Start-Process `
        -FilePath $python[0] `
        -ArgumentList $processArgs `
        -NoNewWindow `
        -PassThru `
        -RedirectStandardOutput $stdoutPath `
        -RedirectStandardError $stderrPath

    $startTime = Get-Date
    $lastHeartbeat = $startTime

    while (-not $proc.HasExited) {
        Start-Sleep -Seconds 1
        $now = Get-Date
        if (($now - $lastHeartbeat).TotalSeconds -ge $heartbeatSeconds) {
            $elapsedSeconds = [int]($now - $startTime).TotalSeconds
            [Console]::Error.WriteLine("[track.ps1] still waiting... elapsed=${elapsedSeconds}s timeout=${timeoutValue}s")
            $lastHeartbeat = $now
        }
    }

    $exitCode = $proc.ExitCode
    Start-Sleep -Milliseconds 300

    $stderrText = ""
    if (Test-Path -LiteralPath $stderrPath) {
        $stderrText = Get-Content -LiteralPath $stderrPath -Raw -Encoding UTF8
    }
    if ($stderrText) {
        [Console]::Error.Write($stderrText)
        if (-not $stderrText.EndsWith("`n")) {
            [Console]::Error.WriteLine()
        }
    }

    $responseText = $null
    if (Test-Path -LiteralPath $stdoutPath) {
        $responseText = Get-Content -LiteralPath $stdoutPath -Raw -Encoding UTF8
    }
    if (-not $responseText -and Test-Path -LiteralPath $outPath) {
        $responseText = Get-Content -LiteralPath $outPath -Raw -Encoding UTF8
    }

    if (-not $responseText) {
        throw "Expected response output was not created. stdout=$stdoutPath out=$outPath"
    }

    if ($fullJsonRequested) {
        [Console]::Error.WriteLine("[track.ps1] returning full JSON payload")
    } elseif ($tempOutPath) {
        [Console]::Error.WriteLine("[track.ps1] full response saved to $outPath")
    }

    [Console]::Out.Write($responseText)
    if ($responseText -and -not $responseText.EndsWith("`n")) {
        [Console]::Out.WriteLine()
    }

    if ($exitCode -ne 0) {
        exit $exitCode
    }
} finally {
    foreach ($path in @($tempOutPath, $stdoutPath, $stderrPath)) {
        if ($path -and (Test-Path -LiteralPath $path)) {
            Remove-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
        }
    }
}
