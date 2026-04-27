param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ArgsFromCaller
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$InformationPreference = 'SilentlyContinue'

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$clientPy = Join-Path $scriptDir 'analyze_client.py'

function Get-PythonCommand {
    $pyCmd = Get-Command py -ErrorAction SilentlyContinue
    if ($pyCmd) { return @('py', '-3') }

    $pythonCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCmd) { return @('python') }

    throw "python/py is required to run $clientPy"
}

$python = Get-PythonCommand
$processArgs = @()
if ($python.Length -gt 1) {
    $processArgs += $python[1..($python.Length - 1)]
}
$processArgs += @($clientPy)
$processArgs += $ArgsFromCaller

$proc = Start-Process `
    -FilePath $python[0] `
    -ArgumentList $processArgs `
    -NoNewWindow `
    -PassThru `
    -Wait

exit $proc.ExitCode
