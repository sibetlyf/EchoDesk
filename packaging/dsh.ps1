$ErrorActionPreference='Stop'
$rev='a27af8b2726eccfcbdbffc1c79b5100248bb81bc'
if(!(Test-Path .scratch/dsh11)){
    git init .scratch/dsh11
    if($LASTEXITCODE){throw 'Cannot create DSH checkout'}
    git -C .scratch/dsh11 fetch --depth=1 https://github.com/deepseek-ai/deepseek-harness.git $rev
    if($LASTEXITCODE){throw 'Cannot fetch DSH'}
    git -C .scratch/dsh11 checkout --detach FETCH_HEAD
    if($LASTEXITCODE){throw 'Cannot fetch official DSH revision'}
}
if((Get-FileHash (Get-Command node.exe).Source).Hash -ne '3602F2BB1A10F2CBAB4C36886218A33C1AB3DB87290E73B033C46C77147D0237'){throw 'Use Node v24.19.0 Windows x64'}
node packaging/dsh.mjs
if($LASTEXITCODE){throw 'DSH build failed'}
$file='build/dsh/Node-LICENSE.txt'
if(!(Test-Path $file)){
    curl.exe -fsSL https://raw.githubusercontent.com/nodejs/node/v24.19.0/LICENSE -o $file
    if($LASTEXITCODE){throw 'Cannot fetch Node license'}
}
if((Get-FileHash $file).Hash -ne '148EACF7863EF4329224A29398623077200A27194AA075569FAF4A0A85566CA5'){throw 'Invalid Node license'}
