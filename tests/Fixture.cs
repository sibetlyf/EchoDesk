using System;
using System.Drawing;
using System.Windows.Forms;
class Fixture : Form {
 protected override bool ShowWithoutActivation {get{return true;}}
 public Fixture(string state){
  Text="EchoDesk · 本机入会控件自测";ClientSize=new Size(360,155);ShowInTaskbar=false;
  StartPosition=FormStartPosition.Manual;Location=new Point(20,30);
  if(state=="live"){Btn("离开会议",0);Btn("共享屏幕",1);}
  else if(state=="ended"||state=="reconnect"||state=="waiting"){
   Controls.Add(new Label{Text=state=="ended"?"会议已结束":state=="reconnect"?"正在重新连接":"等候室",AutoSize=true});
  }else if(state=="portal"){Btn("快速会议",0);Btn("加入会议",1);}
  else{
   Controls.Add(new TextBox{AccessibleName="会议号",Text=(state=="filled"||state=="chain")?"":state=="mismatch"?"654321098":"123456789",Width=260,Left=6,Top=10});
   Btn(state=="privacy"?"静音":"解除静音",0);Btn("开启视频",1);
   Btn("加入会议",2).Click+=(s,e)=>{Text="submitted";if(state=="chain"){Controls.Clear();Btn("离开会议",0);Btn("共享屏幕",1);}};
  }
  Shown+=(s,e)=>{
   Console.WriteLine(Handle.ToInt64());
   if(state=="controlled"){
    var thread=new System.Threading.Thread(()=>{
     string line;
     while((line=Console.ReadLine())!=null){
      string command=line;
      Invoke(new Action(()=>{
       Controls.Clear();
       if(command=="live"){Btn("离开会议",0);Btn("共享屏幕",1);}
       else if(command=="lobby"){Btn("快速会议",0);Btn("加入会议",1);}
       else Controls.Add(new Label{Text=command=="ended"?"会议已结束":command=="reconnect"?"正在重新连接":"等候室",AutoSize=true});
       Console.WriteLine(command);
      }));
     }
    });
    thread.IsBackground=true;thread.Start();
   }
  };
  var timer=new Timer{Interval=85000};timer.Tick+=(s,e)=>Close();timer.Start();
 }
 Button Btn(string t,int i){
  Button b=new Button{Text=t,Left=5+115*i,Top=68,Width=108,Height=39};Controls.Add(b);return b;
 }
 [STAThread]static void Main(string[] args){Application.Run(new Fixture(args[0]));}
}
