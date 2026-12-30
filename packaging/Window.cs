using System;
using System.IO;
using System.Drawing;
using System.Diagnostics;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

class Window : Form {
 readonly WebView2 view=new WebView2 {Dock=DockStyle.Fill};
 readonly Timer timer=new Timer {Interval=250};
 readonly string url, store;
 readonly bool test;
 readonly Process owner;
 bool quit;
 Window(string[] args) {
  url="http://127.0.0.1:"+Int32.Parse(args[0]);
  store=args[1];owner=Process.GetProcessById(Int32.Parse(args[2]));
  test=args.Length==4 && args[3]=="--test-window";
  Text="回声 · EchoDesk";
  Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
  StartPosition=FormStartPosition.CenterScreen;
  var screen=Screen.PrimaryScreen.WorkingArea;
  Size=new Size(Math.Min(1380,screen.Width),Math.Min(910,screen.Height));
  MinimumSize=new Size(760,540);
  BackColor=Color.FromArgb(13,12,18);
  view.DefaultBackgroundColor=BackColor;
  Controls.Add(view);
  FormClosing+=(o,e)=>{if(!quit&&e.CloseReason==CloseReason.UserClosing){e.Cancel=true;Hide();}};
  timer.Tick+=(o,e)=>{
   if(owner.HasExited){quit=true;Close();}
   if(test && DateTime.UtcNow>deadline){Environment.ExitCode=2;quit=true;Close();}
  };
  timer.Start();
  Shown+=Initialize;
 }
 DateTime deadline=DateTime.UtcNow.AddSeconds(35);
 async void Initialize(object sender,EventArgs args) {
  try{
   var env=await CoreWebView2Environment.CreateAsync(null,store);
   await view.EnsureCoreWebView2Async(env);
   var core=view.CoreWebView2;
   core.Settings.AreDevToolsEnabled=false;
   core.Settings.IsStatusBarEnabled=false;
   core.Settings.IsWebMessageEnabled=true;
   Rectangle saved=Bounds;
   FormWindowState previous=WindowState;
   core.WebMessageReceived+=(o,e)=>{
    if(!e.Source.StartsWith(url+"/",StringComparison.OrdinalIgnoreCase))return;
    string command;
    try{command=e.TryGetWebMessageAsString();}catch{return;}
    if(command=="mini"&&!TopMost){
     previous=WindowState;
     if(previous!=FormWindowState.Normal)WindowState=FormWindowState.Normal;
     saved=Bounds;
     var area=Screen.FromControl(this).WorkingArea;
     MinimumSize=new Size(360,280);
     Bounds=new Rectangle(area.Right-466,area.Bottom-416,450,400);
     TopMost=true;
    }else if(command=="restore"&&TopMost){
     TopMost=false;
     MinimumSize=new Size(760,540);
     Bounds=saved;WindowState=previous;
    }
   };
   core.DownloadStarting+=(o,e)=>{
    if(!e.DownloadOperation.Uri.StartsWith("blob:"+url+"/",StringComparison.OrdinalIgnoreCase))return;
    string file=Path.GetFileName(e.ResultFilePath);
    string ext=Path.GetExtension(file).ToLowerInvariant();
    if(ext!=".srt"&&ext!=".md"&&ext!=".txt")return;
    var deferral=e.GetDeferral();
    BeginInvoke(new Action(()=>{
     try{
      using(var dialog=new SaveFileDialog{FileName=file,DefaultExt=ext.Substring(1),OverwritePrompt=true}){
       if(dialog.ShowDialog(this)==DialogResult.OK)e.ResultFilePath=dialog.FileName;
       else e.Cancel=true;
      }
     }catch{e.Cancel=true;}
     finally{deferral.Complete();}
    }));
   };
   core.NavigationStarting+=(o,e)=>{
    if(!e.Uri.StartsWith(url+"/",StringComparison.OrdinalIgnoreCase))e.Cancel=true;
   };
   core.NewWindowRequested+=(o,e)=>{
    e.Handled=true;
    Uri u;
    if(!Uri.TryCreate(e.Uri,UriKind.Absolute,out u))return;
    if(e.Uri==url+"/guide.html"){
     var help=new Form{Text="回声 · 操作手册",Width=990,Height=760,Icon=Icon};
     var doc=new WebView2{Dock=DockStyle.Fill};
     help.Controls.Add(doc);help.Show(this);
     doc.CreationProperties=new CoreWebView2CreationProperties{UserDataFolder=store};
     doc.Source=u;
    }else if(u.Scheme=="https" && e.IsUserInitiated) Process.Start(u.AbsoluteUri);
   };
   core.NavigationCompleted+=async(o,e)=>{
    if(!test)return;
    for(int i=0;i<100&&!quit;i++){
     if(await core.ExecuteScriptAsync("!!document.querySelector('#navigation button')")== "true"){
      await core.ExecuteScriptAsync("window.chrome.webview.postMessage('mini')");
      await System.Threading.Tasks.Task.Delay(250);
      if(!TopMost){Environment.ExitCode=3;quit=true;Close();return;}
      await core.ExecuteScriptAsync("window.chrome.webview.postMessage('restore')");
      await System.Threading.Tasks.Task.Delay(250);
      if(TopMost){Environment.ExitCode=4;quit=true;Close();return;}
      WindowState=FormWindowState.Minimized;
      WindowState=FormWindowState.Normal;
      Hide();Show();
      File.WriteAllText(Path.Combine(store,"native-ready"),"ok");
      quit=true;Close();return;
     }
     await System.Threading.Tasks.Task.Delay(150);
    }
   };
   core.Navigate(url+"/");
  }catch(Exception ex){
   Directory.CreateDirectory(store);
   File.WriteAllText(Path.Combine(store,"startup-error.txt"),ex.ToString());
   if(!test)MessageBox.Show("无法启动应用窗口，请检查 Microsoft Edge WebView2 运行时。\r\n"+ex.Message,"回声");
   Environment.ExitCode=1;quit=true;Close();
  }
 }
 [System.Runtime.InteropServices.DllImport("user32.dll")]
 static extern bool SetProcessDpiAwarenessContext(IntPtr context);
 [STAThread] static void Main(string[] args){
  if(args.Length<3)return;
  try {SetProcessDpiAwarenessContext(new IntPtr(-4));} catch(EntryPointNotFoundException){}
  Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
  Application.Run(new Window(args));
 }
}
