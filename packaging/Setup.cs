using System;
using System.IO;
using System.Linq;
using Microsoft.Win32;
using System.IO.Compression;
using System.Drawing;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Security.Cryptography;
using System.Windows.Forms;

class Setup {
 const string Reg=@"Software\Microsoft\Windows\CurrentVersion\Uninstall\EchoDesk-x64";
 static string Base=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","EchoDesk-x64");
 static string[] Links={Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),Environment.GetFolderPath(Environment.SpecialFolder.Programs)};
 static string Safe(string folder,string item){
  string path=Path.GetFullPath(Path.Combine(folder,item));
  if(!path.StartsWith(folder+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase)||item.Contains(":"))throw new IOException("无效路径");
  for(string t=path;t!=folder;t=Path.GetDirectoryName(t)){
   if((File.Exists(t)||Directory.Exists(t)) && (File.GetAttributes(t)&FileAttributes.ReparsePoint)!=0)throw new IOException("目录含重定向");
  }
  return path;
 }
 static string Hash(string p){
  using(var sha=SHA256.Create())using(var data=File.OpenRead(p))return BitConverter.ToString(sha.ComputeHash(data)).Replace("-","").ToLowerInvariant();
 }
 static void Shortcut(string folder,bool create){
  dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
  string target=Path.Combine(folder,"EchoDesk.exe");
  foreach(string dir in Links){
   string path=Path.Combine(dir,"回声 EchoDesk.lnk");
   dynamic link=shell.CreateShortcut(path);
   if(create){link.TargetPath=target;link.WorkingDirectory=folder;link.Save();}
   else if(File.Exists(path)&&link.TargetPath==target)File.Delete(path);
  }
 }
#if SETUP
 static void Extract(string target,IProgress<int> progress){
  if(Directory.Exists(target))throw new IOException("已存在安装目录。请先退出托盘中的回声并卸载旧版，个人数据会保留。");
  string tmp=target+".new-"+Guid.NewGuid().ToString("N");
  Directory.CreateDirectory(tmp);
  using(var zip=ZipFile.OpenRead(Application.ExecutablePath)){
   long total=zip.Entries.Sum(e=>e.Length),done=0;
   if(new DriveInfo(Path.GetPathRoot(target)).AvailableFreeSpace<total+100000000)throw new IOException("空间不足，请预留 600 MB。" );
   var manifest=zip.GetEntry("manifest.sha256");
   manifest.ExtractToFile(Safe(tmp,manifest.FullName));
   foreach(string row in File.ReadLines(Safe(tmp,manifest.FullName))){
    var entry=zip.GetEntry(row.Substring(66));
    string path=Safe(tmp,entry.FullName);
    Directory.CreateDirectory(Path.GetDirectoryName(path));
    entry.ExtractToFile(path);
    if(Hash(path)!=row.Substring(0,64))throw new IOException("文件校验失败 "+entry.FullName);
    done+=entry.Length;
    if(progress!=null)progress.Report((int)(100*done/total));
   }
  }
  Directory.Move(tmp,target);
 }
 [STAThread] static int Main(string[] args){
  if(args.Length==1&&args[0]=="--verify-install"){
   string dir=Path.GetDirectoryName(Application.ExecutablePath);
   try{
    string target=Path.Combine(dir,"verified");
    if(Directory.Exists(target))target=Path.Combine(dir,"verified-"+Guid.NewGuid().ToString("N").Substring(0,8));
    Extract(target,null);
    Links=new string[]{target};Shortcut(target,true);
    if(!File.Exists(Path.Combine(target,"回声 EchoDesk.lnk")))throw new IOException("shortcut");
    File.WriteAllText(Path.Combine(dir,"tested.txt"),target);
    return 0;
   }
   catch(Exception ex){File.WriteAllText(Path.Combine(dir,"verification.log"),ex.ToString());return 1;}
  }
  Application.EnableVisualStyles();
  var f=new Form{Text="安装回声 · EchoDesk",ClientSize=new Size(540,243),StartPosition=FormStartPosition.CenterScreen,MaximizeBox=false,FormBorderStyle=FormBorderStyle.FixedDialog,Font=new Font("Microsoft YaHei UI",10),BackColor=Color.FromArgb(24,22,32),ForeColor=Color.White};
  var title=new Label{Text="回声    EchoDesk",Left=27,Top=25,AutoSize=true,Font=new Font(f.Font.FontFamily,18,FontStyle.Bold)};
  var msg=new Label{Left=29,Top=81,Width=492,Height=74,Text="本地会议助手  ·  1.1.0  ·  Windows x64\r\n仅安装程序。模型可稍后下载、导入或使用云服务。\r\n"+Base};
  var bar=new ProgressBar{Left=30,Width=475,Top=155,Height=6};
  var start=new Button{Text="开始安装",Left=382,Top=179,Width=125,Height=39,FlatStyle=FlatStyle.Flat,BackColor=Color.FromArgb(130,58,222)};
  f.Controls.AddRange(new Control[]{title,msg,bar,start});
  bool ready=false;
  start.Click+=async (o,e)=>{
   try{
    if(ready){Process.Start(new ProcessStartInfo(Path.Combine(Base,"EchoDesk.exe")){WorkingDirectory=Base});f.Close();return;}
    start.Enabled=false;f.ControlBox=false;msg.Text="正在解包并校验应用及本地推理程序…\r\n"+Base;
    var progress=new Progress<int>(p=>bar.Value=p);
    await Task.Run(()=>Extract(Base,progress));
    using(var k=Registry.CurrentUser.CreateSubKey(Reg)){
     k.SetValue("DisplayName","回声 EchoDesk");k.SetValue("DisplayVersion","1.1.0");k.SetValue("InstallLocation",Base);
     k.SetValue("DisplayIcon",Path.Combine(Base,"EchoDesk.exe"));
     k.SetValue("UninstallString","\""+Path.Combine(Base,"Uninstall.exe")+"\"");
    }
    Shortcut(Base,true);ready=true;bar.Value=100;msg.Text="安装完成。请在设置中按需下载或导入模型。\r\n关闭窗口后助手会保留在系统托盘。";start.Text="打开回声";
   }catch(Exception ex){MessageBox.Show(ex.Message,"安装提示");}
   finally{f.ControlBox=true;start.Enabled=true;}
  };
  Application.Run(f);return 0;
 }
#else
 [STAThread] static int Main(string[] args){
  try{
   if(!String.Equals(Path.GetDirectoryName(Application.ExecutablePath),Base,StringComparison.OrdinalIgnoreCase))return 2;
   if(MessageBox.Show("卸载回声？会议、声纹和笔记会保留在本地。请先退出托盘程序。","回声",MessageBoxButtons.OKCancel)!=DialogResult.OK)return 0;
   string manifest=Safe(Base,"manifest.sha256");
   var files=File.ReadAllLines(manifest).Select(r=>Safe(Base,r.Substring(66))).Where(p=>!p.Equals(Application.ExecutablePath,StringComparison.OrdinalIgnoreCase)).ToList();
   foreach(string p in files)if(File.Exists(p))using(File.Open(p,FileMode.Open,FileAccess.Read,FileShare.None)){}
   foreach(string p in files)if(File.Exists(p))File.Delete(p);
   foreach(string p in files.Select(Path.GetDirectoryName).Distinct().OrderByDescending(s=>s.Length)){
    for(string t=p;t!=Base&&Directory.Exists(t)&&!Directory.EnumerateFileSystemEntries(t).Any();t=Path.GetDirectoryName(t))Directory.Delete(t);
   }
   Shortcut(Base,false);Registry.CurrentUser.DeleteSubKeyTree(Reg,false);
   File.Delete(manifest);
   string moved=Path.Combine(Path.GetDirectoryName(Base),"EchoDesk-removed-"+Guid.NewGuid().ToString("N"));
   if(!Directory.EnumerateFileSystemEntries(Base).Skip(1).Any())Directory.Move(Base,moved);
   else MessageBox.Show("其余自有文件已保留。再次安装前请移走原目录。");
   return 0;
  }catch(Exception ex){MessageBox.Show("请退出回声后重试。\r\n"+ex.Message);return 1;}
 }
#endif
}
