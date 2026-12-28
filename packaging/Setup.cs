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
 const string Version="1.9.0";
 const string Manifest="manifest.sha256";
 static string Reg=@"Software\Microsoft\Windows\CurrentVersion\Uninstall\EchoDesk-x64";
 static string Base=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","EchoDesk-x64");
 static string[] Links={Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),Environment.GetFolderPath(Environment.SpecialFolder.Programs)};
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
  Directory.CreateDirectory(Path.GetDirectoryName(Base));
  Check(Base);Check(Pending);
  string p=Base+".lock";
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
  if(fresh)Shortcut(false);
  File.Delete(Pending);
  return Retire(next);
 }
 static string Install(IProgress<int> progress){
  using(Exclusive()){
   string kept=Recover();
   string prior=Installed();
   bool upgrade=Directory.Exists(Base);
   if(upgrade){
    if(prior.Length==0)throw new IOException("已有同名目录，未检测到已注册的回声。请先核对目录。");
    Idle();
   }
   string id=Guid.NewGuid().ToString("N"),next=Base+".new-"+id,old=Base+".previous-"+id;
   string temp=Pending+"-"+id;
   using(var f=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None))
   using(var w=new StreamWriter(f)){
    w.WriteLine(id);w.WriteLine(upgrade?"upgrade":"new");w.WriteLine(prior);w.Flush();f.Flush(true);
   }
   File.Move(temp,Pending);
   try{
    Extract(next,progress);
    if(upgrade){Idle();Directory.Move(Base,old);}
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
  bool upgrade=Directory.Exists(Base)||File.Exists(Pending);
  var f=new Form{Text="安装回声 · EchoDesk",ClientSize=new Size(540,258),StartPosition=FormStartPosition.CenterScreen,MaximizeBox=false,FormBorderStyle=FormBorderStyle.FixedDialog,Font=new Font("Microsoft YaHei UI",10),BackColor=Color.FromArgb(24,22,32),ForeColor=Color.White};
  var title=new Label{Text="回声    EchoDesk",Left=27,Top=25,AutoSize=true,Font=new Font(f.Font.FontFamily,18,FontStyle.Bold)};
  var msg=new Label{Left=29,Top=81,Width=492,Height=85,Text="本地会议助手  ·  "+Version+"  ·  Windows x64\r\n"+(upgrade?"请先从托盘退出回声。会议、笔记和已下载模型会保留。":"仅安装程序。模型可稍后下载、导入或使用云服务。")+"\r\n"+Base};
  var bar=new ProgressBar{Left=30,Width=475,Top=171,Height=6};
  var start=new Button{Text=upgrade?"更新或修复":"开始安装",Left=382,Top=194,Width=125,Height=39,FlatStyle=FlatStyle.Flat,BackColor=Color.FromArgb(130,58,222)};
  f.Controls.AddRange(new Control[]{title,msg,bar,start});
  bool ready=false,busy=false;
  f.FormClosing+=(o,e)=>{if(busy)e.Cancel=true;};
  start.Click+=async (o,e)=>{
   try{
    if(ready){Process.Start(new ProcessStartInfo(Path.Combine(Base,"EchoDesk.exe")){WorkingDirectory=Base});f.Close();return;}
    busy=true;start.Enabled=false;f.ControlBox=false;msg.Text="正在解包并校验应用及本地推理程序…\r\n"+Base;
    var progress=new Progress<int>(p=>bar.Value=p);
    string kept=await Task.Run(()=>Install(progress));
    ready=true;bar.Value=100;msg.Text=(upgrade?"更新完成。原有会议和离线模型已保留。":"安装完成。请在设置中按需下载或导入模型。")+"\r\n关闭窗口后助手会保留在系统托盘。";start.Text="打开回声";
    if(kept.Length>0)MessageBox.Show("额外文件已保留在\r\n"+kept,"安装提示");
   }catch(Exception ex){msg.Text=ex.Message;bar.Value=0;MessageBox.Show(ex.Message,"安装提示");}
   finally{busy=false;if(!f.IsDisposed){f.ControlBox=true;start.Enabled=true;}}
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
