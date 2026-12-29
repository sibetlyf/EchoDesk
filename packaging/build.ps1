$ErrorActionPreference='Stop'
& cargo build --manifest-path native/Cargo.toml --release --locked
if($LASTEXITCODE){throw 'Rust audio runtime build failed'}
& ./packaging/dsh.ps1
& ./packaging/probe.ps1
& .venv/Scripts/python.exe -X utf8 packaging/window.py
if($LASTEXITCODE){throw 'Window build failed'}
& .venv/Scripts/python.exe -m PyInstaller --noconfirm --log-level WARN --name EchoDesk --icon build/echo.ico --collect-all imageio_ffmpeg --collect-data soundcard --windowed --onedir --noupx --collect-data docx --collect-data pptx --collect-all sherpa_onnx --collect-all pyaudiowpatch --hidden-import pystray._win32 --collect-data _soundfile_data --hidden-import win32timezone --exclude-module scipy --exclude-module matplotlib --exclude-module torch desktop.py *>build.log
if($LASTEXITCODE){Get-Content build.log -Tail 18; throw 'pack failed'}
& ./packaging/assets.ps1
