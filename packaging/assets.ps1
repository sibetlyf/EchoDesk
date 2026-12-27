$ErrorActionPreference='Stop'
$base='dist/EchoDesk/_internal'
Copy-Item index.html,ui.css,main.js,transcriptFind.js,workspace.js,workspace.css,asr_models.json,optional.json,CallProbe.exe,*LICENSE* -Destination $base -Force
foreach($asset in 'desk.css','extensions.js','THIRD_PARTY.md','UserGuide.md'){if(Test-Path $asset){Copy-Item $asset -Destination $base -Force}}
if(Test-Path "$base/models"){ throw "Model weights must not be in dist. Run build.ps1." }

$op=Split-Path (Get-Command ollama).Source
New-Item -ItemType Directory -Force -Path "$base/runtime/lib/ollama"|Out-Null
Copy-Item -LiteralPath "$op/ollama.exe" -Destination "$base/runtime/" -Force
Copy-Item -Path "$op/lib/ollama/ggml-*.dll" -Destination "$base/runtime/lib/ollama/" -Force
