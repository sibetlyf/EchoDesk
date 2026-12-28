# Run after packaged tests and ZIP verification. Preserve the latest extraction.
[CmdletBinding(SupportsShouldProcess=$true)]
param()
$ErrorActionPreference='Stop'
$root=(Get-Item -LiteralPath $PSScriptRoot).Parent.FullName
$base=Join-Path $root 'release'
function Test-PlainDirectory([string]$path){
    $item=Get-Item -LiteralPath $path -Force
    return $item.PSIsContainer -and $item.FullName -eq $path -and !($item.Attributes -band [IO.FileAttributes]::ReparsePoint)
}
if(!(Test-PlainDirectory $root) -or !(Test-PlainDirectory $base)){throw 'Unexpected release root'}
$current=(Get-Content -LiteralPath (Join-Path $base 'tested.txt') -Raw).Trim()
if((Split-Path $current -Parent) -ne $base -or (Split-Path $current -Leaf) -notmatch '^verified-[a-f0-9]{8}$' -or !(Test-PlainDirectory $current)){throw 'Missing verified build'}
$version=([regex]::Match((Get-Content -LiteralPath (Join-Path $PSScriptRoot 'Setup.cs') -Raw),'const string Version="([\d.]+)"')).Groups[1].Value
$archive="EchoDesk-$version-Windows-x64.zip"
$sum=Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $base $archive)
if((Get-Content -LiteralPath (Join-Path $base "SHA256-$version.txt")) -notcontains ($sum.Hash+'  '+$archive)){throw 'Release ZIP not verified'}
if(!(Test-Path -LiteralPath (Join-Path $current 'EchoDesk.exe') -PathType Leaf)){throw 'Missing application'}
foreach($dir in Get-ChildItem -LiteralPath $base -Directory -Force){
    $path=$dir.FullName
    if($path -eq $current -or $dir.Parent.FullName -ne $base -or $dir.Name -notmatch '^verified-[a-f0-9]{8}$'){continue}
    if(!(Test-PlainDirectory $path)){continue}
    if(Get-Process -ErrorAction SilentlyContinue | Where-Object {$_.Path -like "$path\*"}){continue}
    $entries=Get-ChildItem -LiteralPath $path -Recurse -Force
    if($entries|Where-Object {$_.Attributes -band [IO.FileAttributes]::ReparsePoint}){continue}
    $manifest=Join-Path $path 'manifest.sha256'
    if(!(Test-Path -LiteralPath $manifest -PathType Leaf)){continue}
    $hashes=@{}
    foreach($line in [IO.File]::ReadAllLines($manifest)){
        if($line -notmatch '^([a-f0-9]{64})  (EchoDesk\.exe|Uninstall\.exe|_internal/.+)$'){throw 'Unexpected manifest'}
        $hashes[$Matches[2].Replace('/','\')]=$Matches[1]
    }
    $valid=$hashes.ContainsKey('EchoDesk.exe') -and $hashes.ContainsKey('Uninstall.exe')
    $count=0
    foreach($file in $entries){
        if($file.PSIsContainer){continue}
        $rel=$file.FullName.Substring($path.Length+1)
        if($rel -in 'manifest.sha256','回声 EchoDesk.lnk'){continue}
        if(!$hashes.ContainsKey($rel) -or (Get-FileHash -Algorithm SHA256 -LiteralPath $file.FullName).Hash -ne $hashes[$rel]){$valid=$false;break}
        $count++
    }
    if(!$valid -or $count -ne $hashes.Count){Write-Warning "Kept modified copy $path";continue}
    if($PSCmdlet.ShouldProcess($path,'Remove obsolete verified extraction')){
        Remove-Item -LiteralPath $path -Recurse -Force
        Write-Output "Removed $path"
    }
}

# Discard only known generated cache formats. Unexpected contents are kept.
foreach($relative in '__pycache__','tests\__pycache__','build\EchoDesk'){
    $path=Join-Path $root $relative
    if(!(Test-Path -LiteralPath $path -PathType Container)){continue}
    if(!(Test-PlainDirectory $path) -or !(Test-PlainDirectory (Split-Path $path -Parent))){continue}
    $contents=Get-ChildItem -LiteralPath $path -Recurse -Force
    if($contents|Where-Object {$_.Attributes -band [IO.FileAttributes]::ReparsePoint}){continue}
    $allowed=if($relative -eq 'build\EchoDesk'){
        '^(localpycs(\\[^\\]+\.pyc)?|base_library\.zip|EchoDesk\.(exe|pkg)|[a-z]+-\d+\.(toc|pyz)|warn-EchoDesk\.txt|xref-EchoDesk\.html)$'
    }else{'^[^\\]+\.pyc$'}
    if($contents|Where-Object {$_.FullName.Substring($path.Length+1) -notmatch $allowed}){continue}
    if($PSCmdlet.ShouldProcess($path,'Remove generated cache')){
        Remove-Item -LiteralPath $path -Recurse -Force
        Write-Output "Removed $path"
    }
}
