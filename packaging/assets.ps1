$ErrorActionPreference='Stop'
$base='dist/EchoDesk/_internal'
New-Item -ItemType Directory -Force -Path "$base/promo"|Out-Null
Copy-Item promo/EchoDesk-Promo.mp4,promo/EchoDesk-Poster.jpg -Destination "$base/promo" -Force
New-Item -ItemType Directory -Force -Path "$base/native"|Out-Null
Copy-Item build/native/* -Destination "$base/native" -Force
Copy-Item native/windows-LICENSE.txt -Destination "$base/native" -Force
Copy-Item native/target/release/echo_core.dll -Destination "$base/native" -Force
New-Item -ItemType Directory -Force -Path "$base/dsh"|Out-Null
Copy-Item build/dsh/node.exe,build/dsh/loop.mjs,build/dsh/*LICENSE.txt -Destination "$base/dsh" -Force
$playwrightNode=Join-Path $base 'playwright/driver/node.exe'
if(Test-Path -LiteralPath $playwrightNode){
    if(!(Test-Path -LiteralPath "$base/dsh/node.exe")){throw 'Missing shared Node runtime'}
    Remove-Item -LiteralPath $playwrightNode
}
Copy-Item .venv/Lib/site-packages/soxr-1.2.0.dist-info/licenses -Destination "$base/soxr-licenses" -Recurse -Force
foreach($pkg in 'soundcard'){
    $license=Get-Item ".venv/Lib/site-packages/$pkg-*.dist-info/licenses/LICENSE"
    Copy-Item -LiteralPath $license.FullName -Destination "$base/$pkg-LICENSE.txt" -Force
}
Copy-Item .venv/Lib/site-packages/websocket_client-1.9.0.dist-info/licenses/LICENSE -Destination "$base/websocket-client-LICENSE.txt" -Force
New-Item -ItemType Directory -Force -Path "$base/builtin"|Out-Null
$vad="$base/builtin/vad.onnx"
if(Test-Path 'models/vad.onnx'){ Copy-Item models/vad.onnx $vad -Force }
else { Invoke-WebRequest 'https://raw.githubusercontent.com/snakers4/silero-vad/5cd7945676eb32225748052e2e6a0580e4686a08/src/silero_vad/data/silero_vad.onnx' -OutFile $vad }
if((Get-FileHash $vad).Hash -ne '1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3'){throw 'Invalid Silero VAD'}
& node docs/guide.mjs
if($LASTEXITCODE){throw "Guide generation failed"}
Copy-Item docs/guide.js,build/guide.html,RELEASE.md -Destination $base -Force
New-Item -ItemType Directory -Path "$base/docs" -Force|Out-Null
Copy-Item docs/example14.png,docs/handoff14.png,docs/history14.png,docs/conflict15.png,docs/office16.png,docs/reconnect17.png,docs/template18.png -Destination "$base/docs" -Force
Copy-Item index.html,ui.css,main.js,note-worker.js,transcriptFind.js,workspace.js,workspace.css,asr_models.json,optional.json,CallProbe.exe,*LICENSE* -Destination $base -Force
foreach($asset in 'desk.css','extensions.js','THIRD_PARTY.md','UserGuide.md'){if(Test-Path $asset){Copy-Item $asset -Destination $base -Force}}
if(Test-Path "$base/models"){ throw "Model weights must not be in dist. Run build.ps1." }

$op=Split-Path (Get-Command ollama).Source
New-Item -ItemType Directory -Force -Path "$base/runtime/lib/ollama"|Out-Null
Copy-Item -LiteralPath "$op/ollama.exe" -Destination "$base/runtime/" -Force
Copy-Item -Path "$op/lib/ollama/ggml-*.dll" -Destination "$base/runtime/lib/ollama/" -Force
