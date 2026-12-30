# Launch an independent, non-interactive MATLAB instance for this experiment only.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Destination, [Parameter(Mandatory)][int]$Seed)
$ErrorActionPreference = "Stop"
if ($Seed -lt 0 -or $Seed -gt 2147483645) { throw 'Invalid LTE seed.' }
$prog = if ($env:DEEPTELECOM_MATLAB_COM) { $env:DEEPTELECOM_MATLAB_COM } else { 'Matlab.Application.Single' }
if ($prog -notmatch '^Matlab\.Application\.Single(\.\d+\.\d+)?$') { throw 'Only a dedicated MATLAB COM instance is supported.' }
$app = $null
try {
    $app = New-Object -ComObject $prog
    $app.Visible = 0
    $source = $PSScriptRoot.Replace("'","''")
    $target = $Destination.Replace("'","''")
    $token = 'LTE_OK_' + [guid]::NewGuid().ToString('N')
    $command = @"
try
cd('$source');
lte_pair('$target',$Seed);
fprintf(1,'\n$token\n');
catch batchError
disp(getReport(batchError,'extended','hyperlinks','off'));
end
"@
    $answer = [string]$app.Execute($command)
    if (-not $answer.TrimEnd().EndsWith($token,[StringComparison]::Ordinal)) {
        throw ("LTE waveform generation failed. " + $answer.Trim())
    }
    $answer.Substring(0,$answer.LastIndexOf($token,[StringComparison]::Ordinal)).TrimEnd()
} finally {
    if ($null -ne $app) {
        try { $app.Quit() } finally { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($app) }
    }
}
