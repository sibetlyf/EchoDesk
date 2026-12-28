// Exercise the compiled package without touching the actual user install.
using System;
using System.IO;
using System.Reflection;
using Microsoft.Win32;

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
  string reg=@"Software\EchoDeskFixture-"+id;
  string desktop=Path.Combine(root,"Desktop"),menu=Path.Combine(root,"Menu");
  string cmd=args[0];
  if(cmd=="clean"){Registry.CurrentUser.DeleteSubKeyTree(reg,false);return 0;}
  string pkg=args[1];
  setup=Assembly.Load(File.ReadAllBytes(cmd=="remove"?Path.Combine(home,"Uninstall.exe"):pkg)).GetType("Setup");
  Set("Reg",reg);Set("Base",home);Set("Links",new string[]{desktop,menu});
  if(cmd!="remove")Set("Archive",args.Length>2?args[2]:pkg);
  try{
   switch(cmd){
    case "register":Invoke("Register","1.6.0");Invoke("Shortcut",true);break;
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
