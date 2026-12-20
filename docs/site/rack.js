/* ProxSaver rack. World units are shared by the chassis, panels and indicators.
   A fixed orthographic camera keeps the vents legible on small screens. */
function drawRack(ctx, width, height, yaw, pitch, gap, phase, power) {
  const scale = Math.min(width/396, height/(355+Math.max(0,gap-8)*1.6))
  ctx.setTransform(scale,0,0,scale,width/2,height*.506)
  const c=Math.cos(yaw), s=Math.sin(yaw), sn=Math.sin(pitch), cs=Math.cos(pitch)
  const project=([x,y,z])=>[x*c-y*s,(x*s+y*c)*sn-z*cs]
  const ink='#090a0b'
  const hot=power?'#ff7335':'#474746'
  const white=power?'#ffe5be':'#646769'
  function shape(points,fill,line,weight=.5,close=true){
    ctx.beginPath()
    for(let i=0;i<points.length;i++){
      const [x,y]=project(points[i])
      if(i) ctx.lineTo(x,y)
      else ctx.moveTo(x,y)
    }
    if(close)ctx.closePath()
    if(fill){ctx.fillStyle=fill;ctx.fill()}
    if(line){ctx.strokeStyle=line;ctx.lineWidth=weight;ctx.stroke()}
  }
  function grad(start,end,...colors){
    const value=ctx.createLinearGradient(...project(start),...project(end))
    colors.forEach((v,i)=>value.addColorStop(i/(colors.length-1),v))
    return value
  }
  function glow(color,radius,draw){
    ctx.save()
    ctx.shadowColor=color
    ctx.shadowBlur=radius*scale
    draw()
    ctx.restore()
  }
  function outline(x,y,z,d=5){
    return [[-x+d,-y,z],[x-d,-y,z],[x,-y+d,z],[x,y-d,z],[x-d,y,z],[-x+d,y,z],[-x,y-d,z],[-x,-y+d,z]]
  }
  function casing(x,y,z,h,top,front,right,edge,bevel,d=5){
    const a=outline(x,y,z,d), b=outline(x,y,z+h,d)
    // Only the two front-facing panels and their bevels can face the camera.
    for(const i of [1,5,2,4,3]){
      if((i===1 && s<c)||(i===5 && s>c))continue
      const color=i===2?right:i===4?front:i===3?bevel:'#363636'
      shape([a[i],a[i+1],b[i+1],b[i]],color)
    }
    shape(b,top,edge,.65)
  }
  function plane(point){
    return {
      rect(x,y,w,h,fill,line,weight){
        shape([[x,y],[x+w,y],[x+w,y+h],[x,y+h]].map(([u,v])=>point(u,v)),fill,line,weight)
      },
      circle(x,y,r,fill,line){
        const coords=[]
        for(let i=0;i<16;i++){
          const a=Math.PI*i/8
          coords.push(point(x+r*Math.cos(a),y+r*Math.sin(a)))
        }
        shape(coords,fill,line)
      },
      screw(x,y){
        this.circle(x,y,2,ink,'#696969')
        this.circle(x,y,1.3,'#454648')
        this.rect(x-1,y-.27,2,.54,ink)
      }
    }
  }
  function brand(point,x,y,k,color){
    const poly=points=>shape(points.map(([a,b])=>point(x+a*k,y+b*k)),color)
    poly([[0,28],[13,3],[32,3],[35,6],[35,10],[28,22],[14,22],[18,15],[24,15],[27,10],[17,10],[8,28]])
    poly([[12,25],[21,25],[19,29],[10,29]])
  }
  ctx.lineJoin='round'
  const base=-68-gap
  glow('#000',18,()=>shape(outline(127,94,base-3),'#000000bb'))
  casing(117,84,base,6,'#272728',ink,ink,'#242527','#323235')
  for(let i=0;i<3;i++){
    const z=base+6+i*(43+gap),top=z+36
    if(i>0){
      casing(114,83,z-7,7,'#202021','#08090a','#090909','#444445','#151515')
    }
    const lid=grad([-120,-90,top],[115,90,top],'#77787a','#525457','#37383a','#26272a','#424347')
    const front=grad([-120,90,z],[120,90,top],'#333437','#212225','#343538','#202023','#2c2d30')
    const side=grad([122,-88,z],[122,88,top],'#1b1b1e','#101113','#212326')
    casing(122,90,z,36,lid,front,side,'#77797a','#57585c')
    const f=plane((x,h)=>[x,90,z+h])
    const r=plane((y,h)=>[122,y,z+h])
    const roof=(x,y)=>[x,y,top]
    const t=plane(roof)
    f.rect(-117,34.9,234,.9,'#88898a')
    f.rect(-117,1,234,1,'#0e0e0e')
    r.rect(-85,34.7,170,1,'#4d4d4f')
    for(const x of [-111,111]){
      f.screw(x,8);f.screw(x,28)
    }
    // A metal pull tab, intake grille, two drive bays and a bank of signal LEDs.
    f.rect(-104,5,15,26,'#101012','#515255')
    f.rect(-102,6,11,24,i===2?'#ee6222':'#4a4b4c')
    f.rect(-102,28,11,2,i===2?'#ffb386':'#69696a')
    for(let k=0;k<4;k++)f.rect(-100,12+k*3,7,1,'#18181a')
    f.rect(-82,5,103,26,'#090a0b','#474849')
    for(let k=0;k<33;k++){
      const x=-80+k*3
      f.rect(x,6,1.55,24,'#303134')
      f.rect(x,6,.45,24,'#4a4b4e')
    }
    for(const x of [26,54]){
      f.rect(x,5,25,26,'#111113','#535455')
      f.rect(x+2,8,21,21,'#2d2e31')
      f.rect(x+2,26,21,2,'#404143')
      f.rect(x+6,10,13,2,'#111113')
      f.rect(x+6,20,7,2,hot)
      f.rect(x+16,20,3,2,power&&Math.sin(phase*3+x+i)>-.15?'#e1e9d8':'#505152')
    }
    f.rect(84,5,19,26,ink,'#4a4b4d')
    for(let n=0;n<3;n++)f.rect(88+n*4,11,2,12,n<=i?hot:'#393a3b')
    r.rect(-72,6,144,24,'#0e0f10','#333438')
    for(let j=0;j<42;j++){
      const y=-69+j*3.3
      shape([[122,y,z+7],[122,y+1.6,z+7],[122,y+4.6,z+29],[122,y+3,z+29]],'#28292c')
    }
    r.screw(-79,18);r.screw(79,18)
    if(i>0){
      glow(power?'#ff5a0d':'transparent',power?7:0,()=>{
        f.rect(-115,-2.8,230,1.9,hot)
        r.rect(-82,-2.8,164,1.9,power?'#e45617':hot)
        shape([[117,90,z-2.8],[122,85,z-2.8],[122,85,z-1],[117,90,z-1]],hot)
      })
      f.rect(-115,-2,230,.65,white)
    }
    shape(outline(115,83,top),null,'#161719',1)
    shape(outline(114,82,top),null,'#ffffff3b',.65)
    for(const x of [-108,108])for(const y of [-76,76])t.screw(x,y)
    for(let j=0;j<37;j++){
      const x=-92+j*5
      t.rect(x,-74,2,19,'#1c1c1d')
      t.rect(x+2,-74,.7,19,'#ffffff26')
    }
    if(i===2){
      brand(roof,-37,-20,2.1,'#101113')
      glow(power?'#ff5f183e':'transparent',9,()=>brand(roof,-37,-22,2.1,hot))
      for(let m=0;m<18;m++)t.rect(-94+2.6*m,60,m%3===0?2:1,9,'#171819')
      t.rect(66,63,29,4,'#191a1c')
      t.rect(67,64,18,2,hot)
    }
  }
}

function setupRack(){
  const canvas=document.querySelector('#rack')
  const ctx=canvas.getContext('2d')
  const motion=matchMedia('(prefers-reduced-motion: reduce)')
  const pause=document.querySelector('#motion')
  const open=document.querySelector('#explode')
  let angle=.61,tilt=.48,ax=angle,ay=tilt,gap=8,phase=0,drag=null
  let moving=!motion.matches,spread=false,visible=true,frame=0,last=0
  function request(){
    if(!frame&&visible&&!document.hidden)frame=requestAnimationFrame(render)
  }
  function render(now){
    frame=0
    if(!visible||document.hidden)return
    const dt=Math.min(.05,(now-last)/1000)
    if(moving&&dt<1/36&&!drag){request();return}
    last=now
    if(moving&&!drag)phase+=dt
    const goal=spread?47:6+2*Math.cos(phase*1.35)
    const target=drag?ax:ax+.095*Math.sin(phase*.73)
    const step=motion.matches?1:1-Math.exp(-dt*12)
    angle+=(target-angle)*step
    tilt+=(ay-tilt)*step
    gap+=(goal-gap)*step
    const dpr=Math.min(devicePixelRatio||1,2)
    const w=Math.round(canvas.clientWidth*dpr),h=Math.round(canvas.clientHeight*dpr)
    if(!w||!h)return
    if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
    ctx.resetTransform()
    ctx.clearRect(0,0,w,h)
    drawRack(ctx,w,h,angle,tilt,gap,phase,true)
    if(moving||Math.abs(angle-target)+Math.abs(tilt-ay)+Math.abs(gap-goal)>.002)request()
  }
  function position(x,y){
    ax=Math.min(1.33,Math.max(.23,x))
    ay=Math.min(.72,Math.max(.17,y))
    request()
  }
  canvas.onpointerdown=e=>{
    if(!e.isPrimary||e.button!==0)return
    drag={id:e.pointerId,x:e.clientX,y:e.clientY,a:angle,b:tilt}
    canvas.setPointerCapture(e.pointerId)
  }
  canvas.onpointermove=e=>{
    if(drag&&e.pointerId===drag.id)position(drag.a+(e.clientX-drag.x)*.006,drag.b-(e.clientY-drag.y)*.004)
  }
  canvas.onlostpointercapture=()=>{drag=null;request()}
  canvas.onkeydown=e=>{
    if(e.key==='Home')position(.61,.48)
    else if(e.key.startsWith('Arrow')){
      e.preventDefault()
      position(ax+(e.key==='ArrowRight'?.09:e.key==='ArrowLeft'?-.09:0),ay+(e.key==='ArrowUp'?.05:e.key==='ArrowDown'?-.05:0))
    }
  }
  function controls(){
    pause.setAttribute('aria-label',moving?'Pause animation':'Play animation')
    pause.title=pause.getAttribute('aria-label')
    pause.querySelector('path').setAttribute('d',moving?'M8 5v14M16 5v14':'M6 4v16l13-8Z')
    open.querySelector('span').textContent=spread?'Assemble':'Explode'
    open.setAttribute('aria-pressed',String(spread))
    request()
  }
  pause.onclick=()=>{moving=!moving;controls()}
  open.onclick=()=>{
    spread=!spread
    position(.61,spread?.21:.48)
    controls()
  }
  motion.addEventListener('change',()=>{moving=!motion.matches;controls()})
  new ResizeObserver(request).observe(canvas)
  new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;request()}).observe(canvas)
  document.addEventListener('visibilitychange',request)
  controls()
}
