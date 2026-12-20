'use strict'
const get=id=>document.getElementById(id)
function timeLabel(minutes){
  const t=(minutes+23*60)%1440
  return [Math.floor(t/60),t%60].map(n=>String(n).padStart(2,'0')).join(':')
}
function simulate(){
  const time=Number(get('time').value), delay=Number(get('timeout').value)
  const protectedGuest=get('protect').checked, wake=get('wake').checked
  const stop=60+delay, start=wake?420:480
  const idle=!protectedGuest&&time>=60&&time<stop
  const off=!protectedGuest&&time>=stop&&(!wake||time<start)
  get('clock').value=timeLabel(time)
  get('time').setAttribute('aria-valuetext',timeLabel(time))
  get('needle').style.left=time/4.8+'%'
  get('delay').style.width=protectedGuest?'0':delay/4.8+'%'
  get('dormant').style.left=stop/4.8+'%'
  get('dormant').style.width=protectedGuest?'0':(start-stop)/4.8+'%'
  get('state').textContent=off?'Off':idle?'Idle check':'Running'
  get('state').dataset.status=off?'off':idle?'idle':'on'
  get('reason').textContent=time<60?'Activity is still above the idle threshold. The window opens at midnight.':
    protectedGuest?'The workstation responds to the reachability check. The guest stays on.':
    idle?'No activity detected. Shutdown in '+(stop-time)+' minutes if the guest stays idle.':
    off?'Shut down at '+timeLabel(stop)+' after '+delay+' idle minutes. '+(wake?'Scheduled to start at 06:00.':'Automatic restart is off.'):
    'ProxSaver started the guest at 06:00 when the window closed.'
}
for(const id of ['time','timeout','protect','wake'])get(id).oninput=simulate
simulate()

let reset
get('copy').onclick=async()=>{
  const text=get('command'),status=get('copy').querySelector('span')
  clearTimeout(reset)
  try{
    await navigator.clipboard.writeText(text.textContent)
    status.textContent='Copied'
  }catch{
    const range=document.createRange()
    range.selectNodeContents(text)
    window.getSelection().removeAllRanges()
    window.getSelection().addRange(range)
    status.textContent='Copy selection'
  }
  reset=setTimeout(()=>status.textContent='Copy',2400)
}
setupRack()
