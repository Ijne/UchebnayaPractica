param([switch]$Clean)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$projectRoot = [IO.Path]::GetFullPath($PSScriptRoot)
$outputPath = Join-Path $projectRoot 'out'
if ($Clean -and (Test-Path -LiteralPath $outputPath)) {
    $resolvedOutput = [IO.Path]::GetFullPath($outputPath)
    if ($resolvedOutput -ne (Join-Path $projectRoot 'out')) { throw 'Unexpected build path' }
    Remove-Item -LiteralPath $resolvedOutput -Recurse -Force
}
if ($env:JAVA_HOME) { $jdkBin = Join-Path $env:JAVA_HOME 'bin' }
else { $jdkBin = Split-Path (Get-Command javac -ErrorAction Stop).Source }
$javac = Join-Path $jdkBin 'javac.exe'
$libraryPath = Join-Path $projectRoot 'lib'
$jar = Join-Path $libraryPath 'postgresql-42.7.15.jar'
New-Item -ItemType Directory -Force $outputPath,$libraryPath | Out-Null
if (!(Test-Path -LiteralPath $jar)) {
    Invoke-WebRequest 'https://jdbc.postgresql.org/download/postgresql-42.7.15.jar' -OutFile $jar
}
$expectedHash = '9776FCA62DFC84F312D5C1AFF9791F6F3CF56D518A8ECA4A3A8DCA7A95EF8881'
if ((Get-FileHash -LiteralPath $jar -Algorithm SHA256).Hash -ne $expectedHash) {
    throw 'JDBC checksum differs. Remove lib/postgresql-42.7.15.jar and retry.'
}
$sourceFiles = (Get-ChildItem (Join-Path $projectRoot 'src') -Filter '*.java').FullName
& $javac -encoding UTF-8 --release 11 -Xlint:all -Werror -d $outputPath $sourceFiles
if ($LASTEXITCODE -ne 0) { throw 'Java compilation failed' }
Write-Output 'Build passed: Java 11, -Xlint:all -Werror'
