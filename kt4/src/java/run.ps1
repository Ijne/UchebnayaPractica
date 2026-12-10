param([Parameter(ValueFromRemainingArguments=$true)][string[]]$CliArgs)
$ErrorActionPreference = 'Stop'
if ($env:JAVA_HOME) { $jdkBin = Join-Path $env:JAVA_HOME 'bin' }
else { $jdkBin = Split-Path (Get-Command javac -ErrorAction Stop).Source }
$java = Join-Path $jdkBin 'java.exe'
$out = Join-Path $PSScriptRoot 'out'
$jar = Join-Path $PSScriptRoot 'lib/postgresql-42.7.15.jar'
if (!(Test-Path -LiteralPath (Join-Path $out 'DbCli.class'))) { throw 'Run build.ps1 first' }
& $java '-Dfile.encoding=UTF-8' -cp "$out;$jar" DbCli @CliArgs
exit $LASTEXITCODE
