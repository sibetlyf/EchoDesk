'use strict'
// EchoDesk, original 120 BPM motion score. All app images come from capture.py.
// All timing is absolute, so previews and encoded frames have the same camera.
const canvas=document.querySelector('#stage'), g=canvas.getContext('2d',{alpha:false,willReadFrequently:true})
const W=1920,H=1080,pi=Math.PI,TAU=2*pi, assets={}
const names=['home','detect','room','linked','note','calendar','report','done','home2']
const ready=Promise.all(names.map(async key=>{
  const im=new Image(); im.src='assets/'+key+'.png'; await im.decode()
  if(im.naturalWidth!==2880||im.naturalHeight!==1924)throw Error('Unexpected asset '+key)
  assets[key]=im
}))
let T=0
const lim=x=>Math.max(0,Math.min(x,1)), step=(t,a,b)=>lim((t-a)/(b-a))
const ease=x=>x*x*x*(x*(x*6-15)+10)
const smooth=(t,a,b)=>ease(step(t,a,b)), out=(t,a,b)=>1-Math.pow(1-step(t,a,b),4)
const blend=(x,y,p)=>x+(y-x)*p
const white='#fbf9ff', lila='#c6adff', smoke='#c4c2d4', ink='#12101c'
const hold=(alpha,draw)=>{if(alpha<=0)return;g.save();g.globalAlpha*=lim(alpha);draw();g.restore()}
const move=(x,y,s,a,fn)=>hold(a,()=>{g.translate(x,y);g.scale(s,s);fn()})
const linear=(x,y,u,v,...colors)=>{let m=g.createLinearGradient(x,y,u,v);colors.forEach((c,i)=>m.addColorStop(i/(colors.length-1),c));return m}
function glow(x,y,w,h,color,a=1){
  hold(a,()=>{g.translate(x,y);g.scale(w,h);const v=g.createRadialGradient(0,0,0,0,0,1)
  v.addColorStop(0,color);v.addColorStop(1,color+'00');g.fillStyle=v;g.fillRect(-1,-1,2,2)})
}
function shape(x,y,w,h,r){g.beginPath();g.roundRect(x,y,w,h,r)}
function box(x,y,w,h,r,c){shape(x,y,w,h,r);g.fillStyle=c;g.fill()}
function edge(x,y,w,h,r,c,l=2){shape(x,y,w,h,r);g.lineWidth=l;g.strokeStyle=c;g.stroke()}
function arc(x,y,r,a,b,c,l){g.beginPath();g.arc(x,y,r,a,b);g.lineWidth=l;g.strokeStyle=c;g.stroke()}
function dot(x,y,r,c){g.fillStyle=c;g.beginPath();g.arc(x,y,r,0,TAU);g.fill()}
function font(size,weight=600,latin=false){g.font=weight+' '+size+'px '+(latin?'"Segoe UI",':'')+'"Noto Sans SC","Microsoft YaHei",sans-serif'}
function txt(str,x,y,size,weight=600,c=white,align='left',spacing=0,latin=false){
  font(size,weight,latin);g.textAlign=align;g.textBaseline='alphabetic';g.fillStyle=c;g.letterSpacing=spacing+'px';g.fillText(str,x,y)
}
const anim=(str,x,y,size,t,weight=700,c=white,align='left')=>{
  let p=out(t,0,.68)
  hold(p,()=>{g.beginPath();g.rect(0,y-size*1.3,W,y+size*.3-(y-size*1.3));g.clip()
    txt(str,x,y+(1-p)*size*1.25,size,weight,c,align,-size*.025)})
}
function crop(key,sx,sy,sw,sh,x,y,w,h=w*sh/sw){g.drawImage(assets[key],sx*2,sy*2,sw*2,sh*2,x,y,w,h)}
function panel(key,sx,sy,sw,sh,x,y,w,r=30){
  let h=w*sh/sw
  hold(1,()=>{
    g.shadowColor='#03010cc0';g.shadowBlur=70;g.shadowOffsetY=28
    box(x,y,w,h,r,'#0b0a10')
  })
  hold(1,()=>{shape(x,y,w,h,r);g.clip();crop(key,sx,sy,sw,sh,x,y,w)})
  edge(x,y,w,h,r,linear(x,y,x+w,y+h,'#f2eaff88','#bfb6ed26','#e0d2ff44'),1.8)
  return w/sw
}
function tap(x,y,t,s=1){
  let p=smooth(t,-.14,.04)-smooth(t,.04,.24)
  let q=step(t,-.04,.62)
  hold(1-q,()=>{if(q>0){dot(x,y,65*q,'#d0b2ff44');arc(x,y,70*q,0,TAU,'#f2eaff',3)}})
  move(x,y,s*(1-.16*p),1,()=>{
    g.shadowColor='#030207aa';g.shadowBlur=9;g.shadowOffsetY=4
    g.fillStyle='#0b0911';g.strokeStyle='#fffcff';g.lineWidth=3.5;g.lineJoin='round'
    let path=new Path2D('M0 0L8 46L18 34L29 54L39 48L28 29L44 27Z')
    g.fill(path);g.stroke(path)
  })
}
function spot(x,y,w,h,t,r=14){
  const p=out(t,0,.42)
  hold(.8*p*(1-smooth(t,1.12,1.65)),()=>{
    box(x,y,w*p,h,r,'#b89dfb24');edge(x,y,w*p,h,r,'#d7bdff',3)
    glow(x+w*p,y+h/2,60,80,'#a56cff',.36*(1-p))
  })
}
let seed=582994
const rng=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296}
const dust=Array.from({length:178},()=>[rng()*2000,rng()*1120, .6+rng()*1.2,rng()*TAU])
const grain=document.createElement('canvas');grain.width=grain.height=256
let gg=grain.getContext('2d'),px=gg.createImageData(256,256)
for(let i=0;i<px.data.length;i+=4){px.data[i]=px.data[i+1]=px.data[i+2]=rng()*255;px.data[i+3]=255}
gg.putImageData(px,0,0)
let noise=g.createPattern(grain,'repeat')
function landscape(t,hero=false){
  const pass=.5+.5*Math.cos(t*.76)
  let phase=t*.62
  g.fillStyle='#080712';g.fillRect(0,0,W,H)
  glow(1600+200*Math.sin(phase),120,1170,930,'#4921a7',.56)
  glow(500,1080,1180,780,'#4e22aa',.57)
  glow(450*Math.sin(t*.25),220,950,670,'#3136a3',.38)
  glow(1830,1010,1280,910,'#b030ce',.22+.12*pass)
  glow(940,400,970,520,'#251347',.36)
  hold(1,()=>{
    g.globalCompositeOperation='lighter'
    const st=linear(-20,0,W+20,0,'#6197ff','#ab68ff','#ebd7ff','#ac68ff','#ff82e8')
    g.strokeStyle=st
    let base=hero?540:860
    let A=hero?245:180
    for(let j=0;j<55;j++){
      const v=j/54, k=phase+v*2
      g.globalAlpha=(.08+.15*Math.pow(1-v,5))*(hero?1:.65)
      g.lineWidth=j%13===0?1.75:1
      g.beginPath()
      for(let i=-1;i<=111;i++){
        const u=i/110,x=u*W
        const y=base+A*(Math.sin(7.15*u-k)*.8+Math.cos(11.5*u+phase*.78+v*.7)*.47
          +Math.sin(3.95*u+k*.6)*.7+(v-.5)*1.29)
        if(i===-1)g.moveTo(x,y);else g.lineTo(x,y)
      }
      g.stroke()
    }
    for(const [x,y,s,k] of dust){g.globalAlpha=.13+.11*Math.sin(k+t*1.2);dot((x+t*7)%2000-40,(y+t*5*s)%1120-20,s,'#c6b2ff')}
  })
  if(hero)glow(960,540,970,765,'#050313',.82)
  hold(.022,()=>{g.fillStyle=noise;g.fillRect(0,0,W,H)})
}
function brand(x,y,size,t=0,active=0){
  move(x,y,size/100,1,()=>{
    glow(0,0,102,102,'#9658ff',.6)
    box(-50,-50,100,100,28,linear(-55,-55,30,55,'#c58aff','#9951ea','#7029c9','#471680'))
    edge(-50,-50,100,100,28,linear(-50,-50,22,42,'#f7d6ffcc','#fbdfff2e','#bbaaff44'),.8)
    hold(1,()=>{shape(-50,-50,100,100,28);g.clip()
      glow(17,-54,108,60,'#f2bcff',.4)
      let p=-110+step(t,.33,1.42)*220
      box(-50,-50,100,100,0,linear(p-35,-10,p+35,10,'#ffffff00','#ffffff30','#ffffff00'))})
    ;[12,34,22,58,31,14].forEach((v,i)=>{
      const h=blend(v,(12+48*(.5+.5*Math.cos(t*12+i*3.4))),active)
      box(-30+i*11,-h/2,5,h,2.5,'#fffdff')})
  })
}
function meta(t,index,label){
  move(111,87,1,smooth(t,-.12,.42),()=>{
    brand(0,0,55)
    txt('EchoDesk',45,14,39,650,white,'left',-1.1,true)
    txt('0'+index+'    /    '+label,1695,11,26,500,'#d3cbe6','right',1.2)
    box(1717,-4,8,8,4,'#b292ff')
  })
}
function waveform(x,y,w,t){
  let n=47,dx=w/n
  let v=linear(x,y,x+w,y,'#76aaee','#cfbcff','#c695ff','#a559f3')
  for(let i=0;i<n;i++){
    let f=i/n, s=Math.sin(f*pi)**1.45
    let a= Math.sin(i*.54+t*3)*.5+Math.sin(i*.29-t*3.31)*.31+Math.sin(i*.16+t*2.76)*.19
    let h=8+100*s*(.13+.87*Math.abs(a))
    box(x+dx*i,y-h*.5,dx*.54,h,4,v)
  }
}
function opening(t,end=false){
  const fade=end?1-smooth(t,2.82,3):1-smooth(t,3.55,4.05)
  hold(fade,()=>{
    let spread=smooth(t,end?.06:.89,end?.74:1.69)
    let p=out(t,0,end?.55:.75)
    let active=(1-spread)*(.8+.2*Math.cos(t*pi))
    for(let i=0;i<3;i++){
      let a=step(t,.09+i*.22,1.35+i*.22)
      if(a>0)hold((1-a)*.68,()=>arc(960,540,60+out(a,0,1)*650,0,TAU,'#c9aaff',1+3*(1-a)))
    }
    move(960,540-52*spread,(.25+.75*p)*(1+.036*t),p,()=>{
      const x=-303*spread
      const broad=blend(280,160,spread)
      hold(spread,()=>{
        g.beginPath();g.rect(x+broad*.5+10,-200,1100,400);g.clip()
        txt('EchoDesk',x+115-(1-spread)*260,49,139,650,white,'left',-5.8,true)
      })
      brand(x,0,broad,t,active)
    })
    const a=t-(end?.5:1.55)
    hold(out(a,0,.5),()=>txt('回声   ·   AI 会议助手',960,655+(1-out(a,0,.7))*42,45,500,'#ebe3ff','center',3))
    const b=t-(end?.87:2.15)
    hold(out(b,0,.5),()=>txt(end?'把时间留给讨论。':'让每次讨论，都有下文。',960,746+(1-out(b,0,.62))*38,39,400,'#d6c7f5','center',1))
  })
}
function entry(t){
 const pop=smooth(t,1.88,2.47)
 hold(1-pop,()=>{
  let z=out(t,-.23,.81),k=smooth(t,.62,1.78)
  let scale=(.78+.24*z)+.7*k
  let x=blend(966,1147,k)-blend(720,1191,k)*scale,y=blend(540,425,k)-blend(481,111,k)*scale+(1-z)*220
  panel('home',0,0,1440,962,x,y,1440*scale,24)
  let px=x+(1191+15)*scale,py=y+115*scale
  let l=smooth(t,.54,1.68)
  hold(smooth(t,.24,.66),()=>tap(blend(810,px,l),blend(762,py,l),t-1.83,1+.22*k))
 })
 hold(pop,()=>{
  const k=out(t,1.86,2.78),shift=120*(1-k)-12*(t-2)
  panel('detect',450,48,540,441,861+shift,151,931,33)
  spot(889+shift,321,876,111,t-2.79)
  anim('自动检测会议',132,447,90,t-2.02,700,white)
  anim('授权后录音',132,568,90,t-2.13,700,lila)
  anim('也能添加正在运行的应用',139,686,39,t-2.42,400,smoke)
  meta(t-2,1,'会议检测')
  const mv=smooth(t,2.68,4.21)
  hold(smooth(t,2.68,2.99),()=>tap(blend(1320,1623+shift,mv),blend(596,390,mv),-1,1.1))
 })
}

function live(t){
  meta(t,2,'说话人识别')
  const enter=out(t,-.06,.67)
  move(0,80*(1-enter),1,enter,()=>{
    anim('谁说了什么',127,422,90,t-.04)
    anim('一目了然',127,538,92,t-.17,700,lila)
    anim('本地转写，匹配已登记的声纹',134,656,37,t-.42,400,smoke)
    waveform(135,764,443,t)
  })
  let x=808,y=190-16*step(t,0,6)
  const tw=985
  const panelProgress=out(t,-.08,.66)
  move(x+70*(1-panelProgress),y,1,panelProgress,()=>{
    box(0,0,tw,729,34,'#100f1af2')
    edge(0,0,tw,729,34,linear(0,0,tw,729,'#e4d6ff70','#b19adf34','#cbc1fa60'))
    txt('星河交付周会',51,81,42,650)
    txt('示例发言',928,78,27,400,'#bdb5ce','right')
    box(50,116,884,1,0,'#433b54')
    const rows=[
      ['陈可','我负责周五提交星河测试报告。','#c3a4ff',.32,1.2],
      ['周宁','明天我来整理用户反馈。','#8fcef8',1.91,.92],
      ['陈可','参考之前的《星河交付方案》，星河测试报告目前进度百分之七十。','#c3a4ff',3.24,1.85]
    ]
    rows.forEach(([who,line,col,delay,span],ix)=>{
      let local=t-delay, a=out(local,0,.38)
      const top=184+ix*156
      move(0,35*(1-a),1,a,()=>{
        dot(62,top-11,9,col);txt(who,88,top,33,600,col)
        let n=Math.ceil(line.length*step(local,.03,span))
        txt(line.slice(0,Math.min(14,n)),52,top+59,37,450)
        if(n>14&&line.length>14)txt(line.slice(14,n),52,top+115,37,450)
        if(ix===2){let u=out(local,1.53,2.06);box(243,top+75,226*u,4,2,'#bd8eff')}
        const h=1-smooth(local,span,span+.47)
        hold(h,()=>{for(let j=0;j<6;j++){const b=8+24*(.5+.5*Math.sin(12*t+j*2.14));box(855+12*j,top-9-b/2,5,b,2,col)}})
      })
    })
  })
}
function records(t){
  meta(t,3,'资料召回')
  const press=smooth(t,2.4,3.06)
  let a=out(t,-.08,.72)
  hold(1-press,()=>{
    const x=820+105*(1-a)-t*10,y=277+42*(1-a)
    let z=panel('linked',299,517,415,230,x,y,951,29)
    anim('提到以前的方案',123,449,83,t-.03)
    anim('原文就在手边',123,562,85,t-.16,700,lila)
    anim('从已共享的文档里，找到相关段落',129,675,35,t-.36,400,smoke)
    let k=smooth(t,.81,2.15)
    hold(smooth(t,.79,1.19),()=>tap(blend(1553,x+62*z,k),blend(808,y+192*z,k)-74*Math.sin(k*pi),t-2.33,1.2))
  })
  hold(press,()=>{
    let a=out(t,2.34,3.23)
    const x=181-11*(t-3), y=332+97*(1-a)
    anim('一键打开，定位到原文',960,243,69,t-2.54,700,white,'center')
    let z=panel('note',567,186,830,290,x,y,1558,30)
    spot(x+31*z,y+217*z,324*z,42*z,t-3.49)
    const cur=smooth(t,3.14,4.88)
    hold(smooth(t,3.1,3.53),()=>tap(blend(1260,x+345*z,cur),blend(790,y+239*z,cur)-97*Math.sin(cur*pi),-1,1))
  })
}
function updates(t){
  meta(t,4,'会议联动')
  const swap=smooth(t,2.7,3.32)
  let a=out(t,-.12,.7)
  hold(1-swap,()=>{
    const y=663
    let value=Math.round(70*out(t,.07,1.39))
    let s=value+'%'
    const shade=linear(85,425,729,721,'#ffffff','#d9c8ff','#a77fff')
    anim('测试报告的进度',135,375,63,t,600)
    txt(s,110,y,303,650,shade,'left',-13,true)
    box(133,742,598,14,7,'#443952')
    box(133,742,598*value/100,14,7,linear(120,750,688,750,'#8253ff','#ecd2ff'))
    glow(133+598*value/100,750,92,58,'#c8b0ff',.43)
    let x=857+(1-a)*128-12*t
    let z=panel('linked',726,306,415,198,x,320,930,29)
    spot(x+z*350,362,z*56,70,t-1.17)
  })
  hold(swap,()=>{
    const y=243+108*(1-out(t,2.66,3.52)), x=937-14*(t-3)
    let z=panel('calendar',253,201,372,274,x,y,842,36)
    spot(x+15*z,y+101*z,342*z,40*z,t-3.76,18)
    anim('明天下午三点',126,428,86,t-2.76,700)
    anim('开星河评审会',126,541,86,t-2.9,700,lila)
    anim('时间明确，自动记入本机日历',132,664,39,t-3.13,400,smoke)
    let cur=smooth(t,3.93,5.24)
    hold(smooth(t,3.9,4.25),()=>tap(blend(1630,x+125*z,cur),blend(795,y+121*z,cur),-1,1))
  })
}
function summary(t){
  meta(t,5,'会后整理')
  const p=out(t,-.06,.73), k=smooth(t,1.6,3.72)
  anim('用自己的模板，生成会议纪要',960,254,75,t,700,white,'center')
  anim('任务、负责人、截止日期，一张表说清楚',960,327,35,t-.17,400,smoke,'center')
  const x=196-45*k, y=389+138*(1-p)-28*k
  const width=1528+90*k
  // Shorten the two empty table gutters for type legibility on phone screens.
  const z=width/631,h=z*245
  hold(1,()=>{
    g.shadowColor='#03010ca0';g.shadowBlur=70;g.shadowOffsetY=28;box(x,y,width,h,32,'#15151d')
  })
  hold(1,()=>{
    shape(x,y,width,h,32);g.clip()
    crop('report',256,644,453,245,x,y,453*z+.4,h)
    crop('report',1110,644,150,245,x+453*z,y,150*z+.4,h)
    crop('report',1366,644,28,245,x+603*z,y,28*z,h)
  })
  edge(x,y,width,h,32,'#dcc9ff54')
  const f=(ox,oy,w,h,d)=>spot(x+z*ox,y+z*oy,z*w,z*h,t-d,9)
  f(22,85,177,34,1.13)
  f(201,85,272,34,2.35)
  f(475,85,133,34,3.58)
  f(30,206,243,31,4.77)
}
function progress(t){
  meta(t,6,'工作台')
  const a=out(t,-.08,.71)
  let x=827+(1-a)*127-9*t, y=183
  const z=panel('calendar',639,201,372,274,x,y,974,38)
  const done=smooth(t,1.93,2.23)
  hold(done,()=>{
    shape(x,y,974,274*z,38);g.clip()
    crop('done',639,201,372,274,x,y,974)
  })
  anim('会开完了',120,439,94,t+.01)
  anim('进度接着走',120,556,94,t-.15,700,lila)
  anim('回到工作台，逐项确认',129,676,39,t-.35,400,smoke)
  let h=smooth(t,.42,1.85)
  hold(smooth(t,.42,.8)*(1-smooth(t,2.68,3.19)),()=>tap(blend(1268,x+37*z,h),blend(730,y+111*z,h)-138*Math.sin(h*pi)+100*done,t-1.91,1.1))
  spot(x+14*z,y+53*z,344*z,40*z,t-2.33)
}
let scenes=[[0,t=>opening(t)],[4,entry],[9,live],[15,records],[21,updates],[27,summary],[33,progress],[37,t=>opening(t,true)]]
function render(t){
  T=t;g.imageSmoothingQuality='high'
  let ix=scenes.findLastIndex(([mark])=>t>=mark)
  landscape(t,ix===0||ix===7)
  // Soft beat-matched cuts let the outgoing camera compress as the next panel enters.
  for(let j of [ix-1,ix,ix+1]){
    if(j<0||j>=scenes.length)continue
    let [start,fn]=scenes[j],end=scenes[j+1]?.[0]??42
    let p=start===0?1:smooth(t,start-.2,start+.21),q=smooth(t,end-.22,end+.19)
    move(960+94*(1-p)-95*q,540,.92+p*.08-q*.06,p*(1-q),()=>{g.translate(-960,-540);fn(t-start)})
  }
  for(let [s] of scenes.slice(1)){
    let p=step(t,s-.22,s+.21)
    if(p>0&&p<1)glow(-180+p*2280,495,630,1350,'#d8c2ff',.23*Math.sin(p*pi))
  }
  hold(1-smooth(t,0,.27)+smooth(t,39.72,40),()=>{g.fillStyle='#07060f';g.fillRect(0,0,W,H)})
}
window.promise=ready
window.frame=(t,type='image/jpeg')=>{render(t);return canvas.toDataURL(type,.97).split(',')[1]}
