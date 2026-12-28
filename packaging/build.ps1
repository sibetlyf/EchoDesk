$ErrorActionPreference='Stop'
& ./packaging/probe.ps1
& .venv/Scripts/python.exe -X utf8 packaging/window.py
if($LASTEXITCODE){throw 'Window build failed'}
& .venv/Scripts/python.exe -m PyInstaller --noconfirm --log-level WARN --name EchoDesk --icon build/echo.ico --collect-data soundcard --collect-submodules langgraph.graph --copy-metadata langchain-core --copy-metadata langgraph --windowed --onedir --noupx --collect-data docx --collect-data pptx --collect-all sherpa_onnx --collect-all pyaudiowpatch --hidden-import pystray._win32 --collect-data _soundfile_data --hidden-import win32timezone --exclude-module matplotlib --exclude-module torch desktop.py *>build.log
if($LASTEXITCODE){Get-Content build.log -Tail 18; throw 'pack failed'}
& ./packaging/assets.ps1
