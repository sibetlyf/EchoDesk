using System;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Windows.Forms;

static class SpeechRepair {
 static readonly string[] Names={"tokens.txt","vad.onnx","model.int8.onnx"};
 static readonly string[] Hashes={
  "f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc",
  "1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3",
  "c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51"};
 static string Digest(string path){
  using(var f=File.OpenRead(path))
  using(var sha=SHA256.Create())return BitConverter.ToString(sha.ComputeHash(f)).Replace("-","").ToLowerInvariant();
 }
 static void Plain(string path){
  if((File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)throw new IOException("请使用应用的离线导入功能，目标路径存在重定向。");
 }
 static int Install(string folder){
  Directory.CreateDirectory(folder);
  Plain(folder);
  var temp=new string[Names.Length];
  int count=0;
  try{
   for(int i=0;i<Names.Length;i++){
    var target=Path.Combine(folder,Names[i]);
    if(File.Exists(target)){
     Plain(target);
     if(Digest(target)==Hashes[i])continue;
    }
    temp[i]=Path.Combine(folder,".echo-"+Guid.NewGuid().ToString("N")+".tmp");
    using(var src=Assembly.GetExecutingAssembly().GetManifestResourceStream(Names[i]))
    using(var dst=new FileStream(temp[i],FileMode.CreateNew,FileAccess.Write))src.CopyTo(dst);
    if(Digest(temp[i])!=Hashes[i])throw new IOException("模型校验失败，未写入。");
   }
   for(int i=0;i<Names.Length;i++){
    if(temp[i]==null)continue;
    var target=Path.Combine(folder,Names[i]);
    if(File.Exists(target)){
     Plain(target);
     if(Digest(target)==Hashes[i])continue;
     File.Replace(temp[i],target,target+"."+Guid.NewGuid().ToString("N")+".bak");
    }else File.Move(temp[i],target);
    count++;
   }
   return count;
  }finally{foreach(var file in temp)if(file!=null && File.Exists(file))File.Delete(file);}
 }
 [STAThread] static int Main(){
#if TEST
  var test=Environment.GetEnvironmentVariable("ECHO_REPAIR_TEST");
  if(String.IsNullOrEmpty(test))return 2;
  return Install(test);
#else
  Application.EnableVisualStyles();
  const string title="回声 · 离线修复语音模型";
  try{
   var basePath=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"EchoDesk");
   var folder=Path.Combine(basePath,"models");
   if(MessageBox.Show("请先从托盘退出 EchoDesk。将离线校验并补齐 SenseVoice、词表和断句模型。已有的不同版本会备份，会议记录不受影响。\n\n"+folder+"\n\n现在修复吗？",title,MessageBoxButtons.OKCancel,MessageBoxIcon.Information)!=DialogResult.OK)return 0;
   if(Directory.Exists(basePath))Plain(basePath);
   int count=Install(folder);
   MessageBox.Show((count==0?"三个文件均已校验通过。":"已修复 "+count+" 个文件。")+"请重新打开 EchoDesk。",title);
   return 0;
  }catch(Exception ex){MessageBox.Show(ex.Message,title,MessageBoxButtons.OK,MessageBoxIcon.Error);return 1;}
#endif
 }
}
