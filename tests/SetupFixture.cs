// Exercise the compiled package without touching the actual user install.
using System;
using System.IO;
using System.Reflection;
using Microsoft.Win32;
using System.Windows.Forms;
using System.Linq;

class SetupFixture {
 const BindingFlags Flags=BindingFlags.Static|BindingFlags.NonPublic;
 static Type setup;
 static object Invoke(string method,params object[] args){
  try{return setup.GetMethod(method,Flags).Invoke(null,args);}
  catch(TargetInvocationException ex){throw ex.InnerException;}
 }
 static void Set(string key,object val){setup.GetField(key,Flags).SetValue(null,val);}
 [STAThread] static int Main(string[] args){
  string root=Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
  string id=Path.GetFileName(root);
  Guid guid;
  if(!Guid.TryParseExact(id,"N",out guid))return 2;
  string home=Path.Combine(root,"Programs","EchoDesk-x64");
  if(args.Length>3)home=args[3];
  string reg=@"Software\EchoDeskFixture-"+id;
  string desktop=Path.Combine(root,"Desktop"),menu=Path.Combine(root,"Menu");
  string cmd=args[0];
  if(cmd=="clean"){Registry.CurrentUser.DeleteSubKeyTree(reg,false);return 0;}
  string pkg=args[1];
  setup=Assembly.Load(File.ReadAllBytes(cmd=="remove"?Path.Combine(home,"Uninstall.exe"):pkg)).GetType("Setup");
  Set("Reg",reg);Set("Base",home);Set("Links",new string[]{desktop,menu});
  if(cmd!="remove")Set("Archive",args.Length>2?args[2]:pkg);
  try{
   if(cmd=="install"||cmd=="remove"){
    string saved=(string)Invoke("RegisteredPath");
    if(saved.Length>0){
     if(saved!=home)throw new Exception("Unexpected registered path");
     Set("Base",saved);
    }
   }
   switch(cmd){
    case "validate":Invoke("Destination",args[2]);break;
    case "form":
     Set("Archive",pkg);
     Set("Base",Path.Combine(root,"Programs","EchoDesk-x64"));
     bool clicked=false,done=false;
     var timer=new Timer{Interval=120};
     timer.Tick+=(sender,e)=>{
      if(Application.OpenForms.Count==0)return;
      var f=Application.OpenForms[0];
      var path=f.Controls.OfType<TextBox>().Single();
      var buttons=f.Controls.OfType<Button>().ToArray();
      if(!clicked){
       if(path.ReadOnly||!buttons[0].Enabled||buttons[1].Text!="开始安装")throw new Exception("Cannot choose destination");
       path.Text=home;
       clicked=true;buttons[1].PerformClick();
      }else if(buttons[1].Text=="打开回声"){
       done=path.ReadOnly&&path.Text==home&&!buttons[0].Enabled;
       timer.Stop();f.Close();
      }
     };
     timer.Start();Invoke("Main",new object[]{new string[0]});
     if(!done)throw new Exception("Form install failed");
     break;
    case "register":Invoke("Register","1.9.0");Invoke("Shortcut",true);break;
    case "install":Console.WriteLine(Invoke("Install",new object[]{null}));break;
    case "recover":Console.WriteLine(Invoke("Recover"));break;
    case "remove":Console.WriteLine(Invoke("Remove"));break;
    case "transient":
     using(var shortLock=File.Open(Path.Combine(home,"_internal","UserGuide.md"),FileMode.Open,FileAccess.Read,FileShare.Read)){
      var release=new System.Threading.Thread(()=>{System.Threading.Thread.Sleep(480);shortLock.Dispose();});
      release.Start();
      Invoke("Idle");
      release.Join();
     }break;
    case "lock":
     using(File.Open(Path.Combine(home,"_internal","UserGuide.md"),FileMode.Open,FileAccess.Read,FileShare.Read)){
      Invoke("Install",new object[]{null});
     }break;
    case "busy":
     using((IDisposable)Invoke("Exclusive")){Invoke("Install",new object[]{null});}break;
    default:return 2;
   }
   return 0;
  }catch(Exception ex){Console.OutputEncoding=System.Text.Encoding.UTF8;Console.Error.WriteLine(ex);return 1;}
 }
}
