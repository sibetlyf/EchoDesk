$ErrorActionPreference='Stop'
$fw="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319"
& "$fw\csc.exe" /nologo /codepage:65001 /target:exe /optimize /out:CallProbe.exe /reference:"$fw\WPF\UIAutomationClient.dll" /reference:"$fw\WPF\UIAutomationTypes.dll" /reference:"$fw\WPF\WindowsBase.dll" packaging\CallProbe.cs
if($LASTEXITCODE){throw 'UIA helper failed'}
