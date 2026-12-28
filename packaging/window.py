"""Compile the WinForms desktop host. Keep the SDK outside the application payload."""
from pathlib import Path
from zipfile import ZipFile
import hashlib, subprocess, os, requests
root=Path(__file__).resolve().parents[1]
os.chdir(root)
package=Path('.scratch/webview.nupkg')
package.parent.mkdir(exist_ok=True)
if not package.exists():
    response=requests.get('https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.2210.55/microsoft.web.webview2.1.0.2210.55.nupkg',timeout=45)
    response.raise_for_status()
    package.write_bytes(response.content)
if hashlib.sha256(package.read_bytes()).hexdigest()!='c0945ddfe38272f10f24673a1cb07b54b018f614eec85d3e830628369039ad3d':
    raise ValueError('WebView2 SDK digest mismatch')
dest=Path('build/native')
dest.mkdir(exist_ok=True,parents=True)
refs=['Microsoft.Web.WebView2.'+x+'.dll' for x in ['WinForms','Core']]
with ZipFile(package) as z:
    for name in refs:(dest/name).write_bytes(z.read('lib/net45/'+name))
    (dest/'WebView2Loader.dll').write_bytes(z.read('runtimes/win-x64/native/WebView2Loader.dll'))
    (dest/'WebView2-LICENSE.txt').write_bytes(z.read('LICENSE.txt'))
from PIL import Image,ImageDraw
image=Image.new('RGBA',(128,128))
draw=ImageDraw.Draw(image)
draw.rounded_rectangle((0,0,127,127),radius=32,fill='#8832e4')
for x,h in [(24,14),(44,30),(64,20),(84,40),(104,12)]:
    draw.line((x,64-h,x,64+h),fill='white',width=8)
image.save('build/echo.ico')
compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
subprocess.run([compiler,'/nologo','/codepage:65001','/target:winexe','/platform:x64','/win32icon:build\\echo.ico',
    '/out:build\\native\\EchoDeskWindow.exe','/reference:System.Windows.Forms.dll','/reference:System.Drawing.dll',
    *['/reference:'+str(dest/x) for x in refs],str(root/'packaging/Window.cs')],check=True)
