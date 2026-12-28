using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using Microsoft.Win32;
using System.IO.Compression;
using System.Drawing;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Security.Cryptography;
using System.Windows.Forms;

class Setup {
 const string Version="1.9.1";
 const string Manifest="manifest.sha256";
 static string Reg=@"Software\Microsoft\Windows\CurrentVersion\Uninstall\EchoDesk-x64";
 static string Base=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","EchoDesk-x64");
 static string[] Links={Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),Environment.GetFolderPath(Environment.SpecialFolder.Programs)};
 static string Destination(string input){
  string path=(input??"").Trim().Trim('"').Replace('/','\\').TrimEnd('\\');
  if(path.Length<4 || !Char.IsLetter(path[0]) || path[1]!=':' || path[2]!='\\' ||
     path.Substring(3).Split('\\').Any(s=>s.Length==0||s.EndsWith(".")||s.EndsWith(" ")||s.IndexOfAny(Path.GetInvalidFileNameChars())>=0))
   throw new IOException("请选择本机磁盘中的独立文件夹，不能直接安装到盘符根目录。");
  path=Path.GetFullPath(path);
  if(path.Length>110)throw new IOException("安装路径过长，请选择较短的文件夹（最多 110 个字符）。");
  var drive=new DriveInfo(Path.GetPathRoot(path));
  if(!drive.IsReady||drive.DriveType!=DriveType.Fixed)throw new IOException("请选择可用的本地固定磁盘。");
  string data=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"EchoDesk");
  if(Same(path,data)||path.StartsWith(data+"\\",StringComparison.OrdinalIgnoreCase))
   throw new IOException("请将程序与会议资料目录分开存放。");
  for(string p=path;p!=null;p=Path.GetDirectoryName(p))Check(p);
  if(File.Exists(path))throw new IOException("该位置已有同名文件，请更换目录。");
  return path;
 }
 static string RegisteredPath(){
  using(var k=Registry.CurrentUser.OpenSubKey(Reg)){
   return k==null?"":Destination(k.GetValue("InstallLocation") as string);
  }
 }
 static string Pending { get {return Base+".pending";} }
 static bool Same(string a,string b){return String.Equals(a,b,StringComparison.OrdinalIgnoreCase);}
 static void Check(string path){
  try{
   if((File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)throw new IOException("安装路径含目录链接，请检查 "+path);
  }catch(FileNotFoundException){}catch(DirectoryNotFoundException){}
 }
 static string Safe(string folder,string item){
  string path=Path.GetFullPath(Path.Combine(folder,item));
  if(!path.StartsWith(folder+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase)||item.Contains(":")||
     item.Split('/','\\').Any(s=>s.Length==0||s.EndsWith(".")||s.EndsWith(" ")))throw new IOException("无效文件路径");
  for(string t=path;!Same(t,folder);t=Path.GetDirectoryName(t))Check(t);
  return path;
 }
 static string Hash(string p){
  using(var sha=SHA256.Create())using(var data=File.OpenRead(p))return BitConverter.ToString(sha.ComputeHash(data)).Replace("-","").ToLowerInvariant();
 }
 static Dictionary<string,string> Inventory(string folder){
  Check(folder);
  var list=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
  foreach(string row in File.ReadLines(Safe(folder,Manifest))){
   if(row.Length<=66 || row.Substring(64,2)!="  "||!row.Take(64).All(Uri.IsHexDigit))throw new IOException("安装清单损坏");
   string item=row.Substring(66);
   if(item!="EchoDesk.exe"&&item!="Uninstall.exe"&&!item.StartsWith("_internal/",StringComparison.Ordinal))throw new IOException("未知文件 "+item);
   Safe(folder,item);
   list.Add(item,row.Substring(0,64));
  }
  if(!list.ContainsKey("EchoDesk.exe")||!list.ContainsKey("Uninstall.exe")||!list.ContainsKey("_internal/CallProbe.exe"))throw new IOException("安装清单不完整");
  return list;
 }
 static IDisposable Exclusive(){
  Base=Destination(Base);
  Directory.CreateDirectory(Path.GetDirectoryName(Base));
  Check(Base);Check(Pending);
  string p=Path.Combine(Path.GetTempPath(),Path.GetFileName(Reg)+".setup.lock");
  try{return new FileStream(p,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None,1,FileOptions.DeleteOnClose);}
  catch(IOException){throw new IOException("另一个安装或卸载程序正在运行，请稍后再试。");}
 }
 static void Idle(){
  var files=Inventory(Base);
  int retries=0;
  foreach(string item in files.Keys){
   string p=Path.Combine(Base,item);
   if(!File.Exists(p))continue;
   while(true){
    try{
     using(File.Open(p,FileMode.Open,FileAccess.Read,FileShare.None)){}
     break;
    }catch(IOException ex){
     int code=ex.HResult&0xffff;
     if(code!=32&&code!=33)throw;
     if(retries>=5)throw new IOException("回声文件仍被占用，请退出托盘后重试。文件为 "+item,ex);
     System.Threading.Thread.Sleep(80<<retries++);
    }
   }
  }
 }
 // Only remove unchanged package files. Anything else remains in a separate directory.
 static string Retire(string folder){
  if(!Directory.Exists(folder))return "";
  try{
   Check(folder);
   string manifest=Safe(folder,Manifest);
   if(File.Exists(manifest)){
    var files=Inventory(folder);
    var dirs=new HashSet<string>();
    foreach(var item in files){
     string p=Safe(folder,item.Key);
     if(File.Exists(p)&&Hash(p)==item.Value)File.Delete(p);
     for(string dir=Path.GetDirectoryName(p);!Same(dir,folder);dir=Path.GetDirectoryName(dir))dirs.Add(dir);
    }
    foreach(string dir in dirs.OrderByDescending(s=>s.Length)){
     if(Directory.Exists(dir)&&!Directory.EnumerateFileSystemEntries(dir).Any())Directory.Delete(dir);
    }
    File.Delete(manifest);
   }
   if(!Directory.EnumerateFileSystemEntries(folder).Any()){Directory.Delete(folder);return "";}
  }catch(IOException){}catch(UnauthorizedAccessException){}
  return folder;
 }
 static void Shortcut(bool create){
  dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
  string target=Path.Combine(Base,"EchoDesk.exe");
  foreach(string dir in Links.Distinct()){
   if(String.IsNullOrWhiteSpace(dir))continue;
   string path=Path.Combine(dir,"回声 EchoDesk.lnk");
   Check(path);
   dynamic link=shell.CreateShortcut(path);
   if(File.Exists(path)){
    if(!create&&Same((string)link.TargetPath,target))File.Delete(path);
   }else if(create){link.TargetPath=target;link.WorkingDirectory=Base;link.Save();}
  }
 }
 static string Installed(){
  using(var k=Registry.CurrentUser.OpenSubKey(Reg)){
   if(k==null)return "";
   if(!Same((string)k.GetValue("InstallLocation"),Base))throw new IOException("已注册的安装位置与目标目录不一致。");
   return (string)k.GetValue("DisplayVersion","");
  }
 }
 static void Register(string version){
  if(version==""){Registry.CurrentUser.DeleteSubKeyTree(Reg,false);return;}
  using(var k=Registry.CurrentUser.CreateSubKey(Reg)){
   k.SetValue("DisplayName","回声 EchoDesk");k.SetValue("DisplayVersion",version);k.SetValue("InstallLocation",Base);
   k.SetValue("DisplayIcon",Path.Combine(Base,"EchoDesk.exe"));
   k.SetValue("UninstallString","\""+Path.Combine(Base,"Uninstall.exe")+"\"");
  }
 }
#if SETUP
 static string Archive=Application.ExecutablePath;
 static void Extract(string target,IProgress<int> progress){
  if(Directory.Exists(target))throw new IOException("临时目录已存在。");
  Directory.CreateDirectory(target);
  using(var zip=ZipFile.OpenRead(Archive)){
   long total=zip.Entries.Sum(e=>e.Length),done=0;
   if(new DriveInfo(Path.GetPathRoot(target)).AvailableFreeSpace<total+100000000)throw new IOException("空间不足，请预留 600 MB。" );
   var manifest=zip.GetEntry(Manifest);
   if(manifest==null)throw new IOException("未找到安装清单");
   manifest.ExtractToFile(Safe(target,Manifest));
   int last=0;
   foreach(var item in Inventory(target)){
    var entry=zip.GetEntry(item.Key);
    if(entry==null)throw new IOException("缺少安装文件 "+item.Key);
    string path=Safe(target,item.Key);
    Directory.CreateDirectory(Path.GetDirectoryName(path));
    entry.ExtractToFile(path);
    if(Hash(path)!=item.Value)throw new IOException("文件校验失败 "+entry.FullName);
    done+=entry.Length;
    int step=(int)(96*done/total);
    if(progress!=null&&step>last){progress.Report(step);last=step;}
   }
  }
 }
 // The journal outlives the two directory renames. Restore the pre-install state on retry.
 static string Recover(){
  if(!File.Exists(Pending))return "";
  string[] state=File.ReadAllLines(Pending);
  Guid id;
  if(state.Length!=3||!Guid.TryParseExact(state[0],"N",out id)||(state[1]!="new"&&state[1]!="upgrade"))
   throw new IOException("安装记录异常，已保留原文件。");
  string next=Base+".new-"+state[0],old=Base+".previous-"+state[0];
  Check(next);Check(old);Check(Base);
  bool fresh=state[1]=="new";
  if(Directory.Exists(old)||fresh){
   if(Directory.Exists(Base)){
    if(Directory.Exists(next))throw new IOException("安装目录冲突，请核对后重试。");
    Idle();
    Directory.Move(Base,next);
   }
   if(!fresh)Directory.Move(old,Base);
  }
  if(!fresh&&!Directory.Exists(Base))throw new IOException("旧版目录缺失，已保留安装记录。");
  Register(state[2]);
  if(fresh||state[2]=="")Shortcut(false);
  File.Delete(Pending);
  return Retire(next);
 }
 static string Install(IProgress<int> progress){
  using(Exclusive()){
   Installed(); // Recheck the registration after taking the per-user lock.
   string kept=Recover();
   string prior=Installed();
   bool empty=prior.Length==0 && Directory.Exists(Base) && !Directory.EnumerateFileSystemEntries(Base).Any();
   bool upgrade=Directory.Exists(Base)&&!empty;
   if(!upgrade && prior.Length>0)throw new IOException("注册目录缺失，请检查安装磁盘和目录。");
   if(upgrade){
    if(prior.Length==0)throw new IOException("该文件夹已有其他文件，请选择空文件夹或新目录。");
    Idle();
   }
   string id=Guid.NewGuid().ToString("N"),next=Base+".new-"+id,old=Base+".previous-"+id;
   string temp=Pending+"-"+id;
   using(var f=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None))
   using(var w=new StreamWriter(f)){
    w.WriteLine(id);w.WriteLine(upgrade||empty?"upgrade":"new");w.WriteLine(prior);w.Flush();f.Flush(true);
   }
   File.Move(temp,Pending);
   try{
    Extract(next,progress);
    if(upgrade)Idle();
    if(empty && Directory.EnumerateFileSystemEntries(Base).Any())throw new IOException("目录内容已变化，请重新选择。");
    if(upgrade||empty)Directory.Move(Base,old);
    Directory.Move(next,Base);
    Shortcut(true);
    Register(Version);
    File.Delete(Pending);
   }catch{
    Recover();
    throw;
   }
   string extra=Retire(old);
   return extra.Length>0?extra:kept;
  }
 }
 [STAThread] static int Main(string[] args){
  if(args.Length==1&&args[0]=="--verify-install"){
   string dir=Path.GetDirectoryName(Application.ExecutablePath);
   try{
    string target=Path.Combine(dir,"verified-"+Guid.NewGuid().ToString("N").Substring(0,8));
    Extract(target,null);
    Base=target;
    Links=new string[]{target};Shortcut(true);
    if(!File.Exists(Path.Combine(target,"回声 EchoDesk.lnk")))throw new IOException("shortcut");
    File.WriteAllText(Path.Combine(dir,"tested.txt"),target);
    return 0;
   }
   catch(Exception ex){File.WriteAllText(Path.Combine(dir,"verification.log"),ex.ToString());return 1;}
  }
  Application.EnableVisualStyles();
  string registered;
  try{registered=RegisteredPath();}
  catch(Exception ex){MessageBox.Show(ex.Message,"安装位置不可用");return 1;}
  if(registered.Length>0)Base=registered;
  bool upgrade=registered.Length>0||File.Exists(Pending);
  var f=new Form{Text="安装回声 · EchoDesk",ClientSize=new Size(580,336),StartPosition=FormStartPosition.CenterScreen,MaximizeBox=false,FormBorderStyle=FormBorderStyle.FixedDialog,Font=new Font("Microsoft YaHei UI",10),BackColor=Color.FromArgb(24,22,32),ForeColor=Color.White};
  var title=new Label{Text="回声    EchoDesk",Left=27,Top=22,AutoSize=true,Font=new Font(f.Font.FontFamily,18,FontStyle.Bold)};
  var msg=new Label{Left=29,Top=71,Width=525,Height=56,Text="本地会议助手  ·  "+Version+"  ·  Windows x64\r\n"+(upgrade?"请先从托盘退出回声。更新将沿用原安装位置。":"仅安装程序。模型可稍后下载、导入或使用云服务。")};
  var label=new Label{Left=29,Top=137,AutoSize=true,Text="安装位置"};
  var path=new TextBox{Left=32,Top=167,Width=411,Text=Base,ReadOnly=upgrade,AccessibleName="安装位置",BackColor=Color.FromArgb(43,40,55),ForeColor=Color.White};
  var browse=new Button{Left=455,Top=163,Width=94,Height=33,Text="浏览…",FlatStyle=FlatStyle.Flat,Enabled=!upgrade};
  var hint=new Label{Left=29,Top=205,Width=526,Height=43,ForeColor=Color.FromArgb(192,186,210),Text=upgrade?"如需更换目录，请先卸载再安装。会议、笔记和模型会保留。":"请选择空文件夹或输入新路径，预留 600 MB。个人资料和模型另外存放。"};
  browse.Click+=(o,e)=>{
   using(var picker=new FolderBrowserDialog{Description="选择安装目录。选择非空文件夹或磁盘时会自动添加 EchoDesk-x64 子目录。",ShowNewFolderButton=true}){
    if(Directory.Exists(path.Text))picker.SelectedPath=path.Text;
    try{
     if(picker.ShowDialog(f)!=DialogResult.OK)return;
     string dir=picker.SelectedPath;
     if(Same(dir,Path.GetPathRoot(dir))||Directory.EnumerateFileSystemEntries(dir).Any())dir=Path.Combine(dir,"EchoDesk-x64");
     path.Text=Destination(dir);
     path.SelectionStart=path.TextLength;path.ScrollToCaret();
    }catch(Exception ex){MessageBox.Show(f,ex.Message,"请选择其他安装位置");}
   }
  };
  var bar=new ProgressBar{Left=32,Width=517,Top=250,Height=6};
  var start=new Button{Text=upgrade?"更新或修复":"开始安装",Left=424,Top=273,Width=125,Height=39,FlatStyle=FlatStyle.Flat,BackColor=Color.FromArgb(130,58,222)};
  f.Controls.AddRange(new Control[]{title,msg,label,path,browse,hint,bar,start});
  bool ready=false,busy=false;
  f.FormClosing+=(o,e)=>{if(busy)e.Cancel=true;};
  start.Click+=async (o,e)=>{
   try{
    if(ready){Process.Start(new ProcessStartInfo(Path.Combine(Base,"EchoDesk.exe")){WorkingDirectory=Base});f.Close();return;}
    Base=Destination(path.Text);
    path.Text=Base;path.ReadOnly=true;browse.Enabled=false;
    busy=true;start.Enabled=false;f.ControlBox=false;msg.Text="正在解包并校验应用及本地推理程序…\r\n"+Base;
    var progress=new Progress<int>(p=>bar.Value=p);
    string kept=await Task.Run(()=>Install(progress));
    ready=true;hint.Text="程序已安装在上方目录。";bar.Value=100;msg.Text=(upgrade?"更新完成。原有会议和离线模型已保留。":"安装完成。请在设置中按需下载或导入模型。")+"\r\n关闭窗口后助手会保留在系统托盘。";start.Text="打开回声";
    if(kept.Length>0)MessageBox.Show("额外文件已保留在\r\n"+kept,"安装提示");
   }catch(Exception ex){msg.Text=ex.Message;bar.Value=0;MessageBox.Show(ex.Message,"安装提示");}
   finally{busy=false;if(!f.IsDisposed){f.ControlBox=true;start.Enabled=true;path.ReadOnly=ready||upgrade;browse.Enabled=!path.ReadOnly;}}
  };
  Application.Run(f);return 0;
 }
#else
 static string Remove(){
  using(Exclusive()){
   if(File.Exists(Pending))throw new IOException("安装尚未完成，请先重新运行安装包恢复。");
   string prior=Installed();
   if(prior.Length==0)throw new IOException("没有找到匹配的应用注册信息。");
   Idle();
   string old=Base+".removed-"+Guid.NewGuid().ToString("N");
   Directory.Move(Base,old);
   try{Shortcut(false);Register("");}
   catch{Directory.Move(old,Base);Register(prior);Shortcut(true);throw;}
   return Retire(old);
  }
 }
 [STAThread] static int Main(string[] args){
  try{
   string exe=Application.ExecutablePath,temp=Path.GetTempPath();
   Base=RegisteredPath();
   if(Base.Length==0)throw new IOException("未找到安装位置。");
   string installed=Safe(Base,"Uninstall.exe");
   if(Same(exe,installed)){
    string copy=Path.Combine(temp,"EchoDesk-remove-"+Guid.NewGuid().ToString("N")+".exe");
    File.Copy(exe,copy);
    Process.Start(new ProcessStartInfo(copy,"--confirm"){WorkingDirectory=temp,UseShellExecute=false});
    return 0;
   }
   if(args.Length!=1||args[0]!="--confirm"||!Same(Path.GetDirectoryName(exe),temp.TrimEnd('\\'))||
      !Path.GetFileName(exe).StartsWith("EchoDesk-remove-")||Hash(installed)!=Hash(exe))return 2;
   if(MessageBox.Show("卸载回声？会议、声纹、模型和笔记会保留在本地。请先退出托盘程序。","回声",MessageBoxButtons.OKCancel)!=DialogResult.OK)return 0;
   string kept=Remove();
   MessageBox.Show(kept.Length>0?"卸载完成，额外文件已保留在\r\n"+kept:"卸载完成，会议资料和模型已保留。","回声");
   return 0;
  }catch(Exception ex){MessageBox.Show("请退出回声后重试。\r\n"+ex.Message);return 1;}
 }
#endif
}
