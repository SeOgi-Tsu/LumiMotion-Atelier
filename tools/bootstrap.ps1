param([string]$Wheels = "")
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$target = Join-Path $root 'runtime'
if (Test-Path -LiteralPath (Join-Path $target '.complete')) {exit 0}
if (Test-Path -LiteralPath $target) {throw 'A runtime folder already exists. Please unpack the project in a new folder.'}
$plan = Get-Content -LiteralPath (Join-Path $root 'runtime-lock.json') -Encoding UTF8 -Raw | ConvertFrom-Json
$build = Join-Path $root ('.setup-' + [Guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($build)
$pkgs = Join-Path $build 'Lib\site-packages'
[void][IO.Directory]::CreateDirectory($pkgs)
Add-Type -AssemblyName System.IO.Compression.FileSystem
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = "SilentlyContinue"
foreach ($item in $plan){
  if ($item.file -notmatch '^[a-zA-Z0-9._-]+$' -or $item.sha256 -notmatch '^[a-f0-9]{64}$'){throw 'Invalid runtime manifest'}
  if (([Uri]$item.url).Scheme -ne 'https' -or ([Uri]$item.url).Host -notin 'www.python.org','files.pythonhosted.org'){throw 'Unsupported distribution host'}
  Write-Host ('Preparing ' + $item.name + ' ' + $item.version)
  $path = Join-Path $build $item.file
  if ($Wheels){
    Copy-Item -LiteralPath (Join-Path $Wheels $item.file) -Destination $path
  }else{
    Invoke-WebRequest -UseBasicParsing -Uri $item.url -OutFile $path
  }
  $digest=(Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash
  if($digest -ne $item.sha256){throw 'Download verification failed.'}
  if($item.name -eq 'python'){$dest=$build}else{$dest=$pkgs}
  [IO.Compression.ZipFile]::ExtractToDirectory($path,$dest)
  Remove-Item -LiteralPath $path
}
[IO.File]::WriteAllLines((Join-Path $build 'python313._pth'),[string[]]@('python313.zip','.','Lib\site-packages','..'),[Text.Encoding]::ASCII)
& (Join-Path $build 'python.exe') -B -X utf8 -c "import numpy, cv2, PIL, ssl, zipfile; print('Runtime ready')"
if($LASTEXITCODE -ne 0){throw 'Cannot load the packaged runtime.'}
[IO.File]::WriteAllText((Join-Path $build '.complete'),'1')
$rootAbs=[IO.Path]::GetFullPath($root)
foreach($candidate in @($build,$target)){
  if([IO.Directory]::GetParent([IO.Path]::GetFullPath($candidate)).FullName -ne $rootAbs){throw 'Invalid package location'}
}
[IO.Directory]::Move($build,$target)
