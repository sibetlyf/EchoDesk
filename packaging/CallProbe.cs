// Reads only a target app's UI Automation tree. No mouse/keyboard or focus fallback.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using System.Windows.Automation;
class CallProbe {
    static bool Is(string text, string pattern) {
        return Regex.IsMatch(text.Trim(), "^(?:"+pattern+")$", RegexOptions.IgnoreCase);
    }
    static string Inspect(IntPtr hwnd,int pid,string code) {
        AutomationElement root=AutomationElement.FromHandle(hwnd);
        if (root==null||root.Current.ProcessId!=pid) return "";
        var filtered=new OrCondition(new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Button),
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Text),
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Edit),
            new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.CheckBox));
        List<AutomationElement> fields=new List<AutomationElement>();
        List<AutomationElement> join=new List<AutomationElement>();
        bool portal=false,mic=false,camera=false,leave=false,media=false,match=false,waiting=false,ended=false,network=false,ambiguous=false;
        var nodes=root.FindAll(TreeScope.Descendants,filtered);
        if(nodes.Count>850)return "";
        foreach(AutomationElement n in nodes){
            var c=n.Current;
            if(c.IsOffscreen||c.IsPassword)continue;
            string name=(c.Name??"").Trim();
            bool button=c.ControlType==ControlType.Button;
            if (Is(name,@"已断开连接|正在重新连接.*|正在重连.*|Reconnecting.*"))network=true;
            if (Is(name,@"等待主持人.*|等候室|Waiting for the host.*|请求已发送"))waiting=true;
            if (Is(name,@"会议已结束|主持人已结束会议|This meeting has ended"))ended=true;
            if(button&&Is(name,@"离开会议|结束会议|离开|挂断|Leave( meeting)?|Hang up|End meeting"))leave=true;
            if(button&&Is(name,@"静音|解除静音|取消静音|共享屏幕|开启视频|关闭视频|Mute|Unmute|Share screen"))media=true;
            // Look for a preview even during read-only detection.
            if(c.ControlType==ControlType.Edit&&c.IsEnabled&&Regex.IsMatch(name+" "+c.AutomationId,@"会议号|会议码|Meeting.?ID|meeting.?code",RegexOptions.IgnoreCase))fields.Add(n);
            if(c.ControlType==ControlType.Text&&Regex.IsMatch(name,@"^(会议号|会议码|Meeting ID)?\s*[:：]?\s*[\d -]+$",RegexOptions.IgnoreCase)&&Regex.Replace(name,@"\D","")==code)match=true;
            if (!button||!c.IsEnabled) continue;
            if(Is(name,@"快速会议|预约会议|预定会议|发起会议|New meeting|Schedule meeting"))portal=true;
            if(Is(name,@"加入会议|加入|立即加入|Join( meeting)?|Join now"))join.Add(n);
            if(Is(name,@"解除静音|取消静音|打开麦克风|开启麦克风|Unmute"))mic=true;
            if(Is(name,@"开启视频|打开摄像头|开启摄像头|Start video|Turn on camera"))camera=true;
            if(Is(name,@"静音|关闭视频|Mute|Stop video|关闭摄像头"))ambiguous=true;
        }
        if(ended)return "ended";
        if(network)return "reconnect";
        if(waiting)return "waiting";
        if(leave&&media)return "live";
        if(code=="-"&&portal&&join.Count>0&&!leave&&!media&&!camera&&!mic)return "lobby";
        if(code=="-")return join.Count>0&&(fields.Count>0||camera||mic||ambiguous)?"preview":"";
        if(leave||!Regex.IsMatch(code,@"^\d{6,11}$"))return "";
        if(fields.Count>1)return "verify";
        if(fields.Count==1){
            object value;
            if(!fields[0].TryGetCurrentPattern(ValuePattern.Pattern,out value))return "verify";
            var v=(ValuePattern)value;
            string normalized=Regex.Replace(v.Current.Value,@"[ -]","");
            if(normalized==""&&!v.Current.IsReadOnly){v.SetValue(code);return "filled";}
            if(normalized!=code)return "mismatch";
            match=true;
        }
        if(!match&&portal&&fields.Count==0&&join.Count==1&&!camera&&!mic&&!ambiguous&&Is(join[0].Current.Name,"加入会议|Join meeting")){
            object nav;
            if(join[0].TryGetCurrentPattern(InvokePattern.Pattern,out nav)){((InvokePattern)nav).Invoke();return "opened";}
        }
        if(!match||join.Count!=1)return "verify";
        if(!mic||!camera||ambiguous)return "privacy";
        object action;
        if(join[0].TryGetCurrentPattern(InvokePattern.Pattern,out action)){
            ((InvokePattern)action).Invoke();
            return "submitted";
        }
        return "verify";
    }
    [MTAThread]
    static void Main(string[] args){
        string state="";
        if(args.Length!=2)return;
        var targets=new List<Tuple<IntPtr,int>>();
        foreach(string h in args[0].Split(',')){
            string[] pair=h.Split(':');
            targets.Add(Tuple.Create(new IntPtr(long.Parse(pair[0])),int.Parse(pair[1])));
        }
        // Check all windows before a write. A portal may sit above an active call.
        if(args[1]=="-"||targets.Count>1){
            var previews=new List<Tuple<IntPtr,int>>();
            bool failed=false;
            foreach(var target in targets){
                try{
                    string next=Inspect(target.Item1,target.Item2,"-");
                    if(next=="waiting"||next=="live"||next=="reconnect"){Console.Write(next);return;}
                    if(next=="preview")previews.Add(target);
                    if(next=="ended"||state==""||state=="lobby"&&next=="preview")state=next;
                }catch(Exception){failed=true;}
            }
            if(args[1]=="-"){Console.Write(state);return;}
            if(failed||previews.Count>1){Console.Write("uncertain");return;}
            if(state=="ended"){Console.Write(state);return;}
            if(previews.Count==1)targets=previews;
        }
        foreach(var target in targets){
            try{
                string next=Inspect(target.Item1,target.Item2,args[1]);
                if(next!="")state=next;
                if(next!=""&&next!="verify")break;
            }catch(Exception){state="uncertain";break;}
        }
        Console.Write(state);
    }
}
