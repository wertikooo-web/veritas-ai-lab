'use strict';

// Pure synchronization helpers, shared with automated tests.
function trackAt(track, t) {
  const rows=track?.frames;
  if (!rows?.length || !Number.isFinite(t) || t<rows[0][0]) return null;
  let lo=0, hi=rows.length;
  while(lo<hi){const mid=(lo+hi)>>1;if(rows[mid][0]<=t)lo=mid+1;else hi=mid;}
  const a=rows[lo-1], b=rows[lo], gap=track.max_gap_seconds || .15;
  if(!a?.[1])return null;
  if(!b || !b[1] || b[0]-a[0]>gap) return t-a[0]<=gap/2?a[1]:null;
  const p=a[1], q=b[1];
  if(p.length!==q.length || b[0]<=a[0]) return p;
  const noseI=track.ids.indexOf(1)*2;
  // Do not interpolate across a large position jump (e.g. camera cut).
  if(noseI>=0 && Math.hypot(p[noseI]-q[noseI],p[noseI+1]-q[noseI+1])>.16)return p;
  const f=(t-a[0])/(b[0]-a[0]);
  return p.map((v,i)=>v+(q[i]-v)*f);
}
function parseTime(v){
  if(!/^\d+(?::[0-5]\d){0,2}$/.test(v))throw Error('Неверный таймкод. Пример: 02:15.');
  const n=v.split(':').reduce((a,b)=>a*60+Number(b),0);
  if(!Number.isSafeInteger(n))throw Error('Неверный таймкод');
  return n;
}
function parseTimeRange(startValue,endValue){
  const parse=(value,field)=>{
    if(!/^\d+(?::[0-5]\d){0,2}$/.test(value))throw Error('Неверный таймкод в поле «'+field+'». Пример: 00:45.');
    const n=value.split(':').reduce((a,b)=>a*60+Number(b),0);
    if(!Number.isSafeInteger(n))throw Error('Слишком большой таймкод в поле «'+field+'».');
    return n;
  };
  const start=parse(startValue.trim()||'0','Начало');
  const value=endValue.trim().toLowerCase().replace(/\s+/g,' ');
  const end=!value||value==='до конца'||value==='до конца видео'?null:parse(value,'Конец');
  if(end!==null&&end<=start)throw Error('Конец должен быть позже начала.');
  if(end!==null&&end-start>1800)throw Error('Фрагмент должен быть не длиннее 30 минут.');
  return {start,end};
}
function stamp(t, decimal=true){
  if(!Number.isFinite(t))return '—';
  const cs=Math.max(0,Math.floor(t*100)), s=Math.floor(cs/100);
  const h=Math.floor(s/3600),m=Math.floor(s/60)%60;
  const pad=n=>String(n).padStart(2,'0');
  return (h?pad(h)+':':'')+pad(m)+':'+pad(s%60)+(decimal?'.'+pad(cs%100):'');
}
function containRect(w,h,vw,vh){
  if(!vw||!vh)return null;
  const f=Math.min(w/vw,h/vh),width=vw*f,height=vh*f;
  return {x:(w-width)/2,y:(h-height)/2,width,height};
}
function frameGeometry(ids,points,vw,vh){
  const point=id=>{const i=ids.indexOf(id)*2;return i<0||i+1>=points.length?null:[points[i]*vw,points[i+1]*vh];};
  const left=point(33),right=point(263),up=point(13),down=point(14),sideA=point(234),sideB=point(454);
  if(!left||!right||!up||!down||!sideA||!sideB)return null;
  const width=Math.hypot(sideB[0]-sideA[0],sideB[1]-sideA[1]);
  if(width<1)return null;
  return {angle:Math.atan2(right[1]-left[1],right[0]-left[0])*180/Math.PI,
    mouth:Math.hypot(up[0]-down[0],up[1]-down[1])/width*100};
}
function audioAt(timeline,t){
  if(!timeline || t<timeline.start || t>=timeline.end)return null;
  const i=Math.floor((t-timeline.start)/timeline.step+1e-8);
  const n=timeline.dbfs[i];return Number.isFinite(n)?n:null;
}
if(typeof module!=='undefined'&&module.exports)module.exports={trackAt,parseTime,parseTimeRange,stamp,containRect,frameGeometry,audioAt};

if(typeof document!=='undefined'){
const $=id=>document.getElementById(id);
const video=$('video'), overlay=$('overlay'), wave=$('waveform');
let objectUrl=null, report=null, sourceLink='', selectedTime=0, busy=false;
let bounds=null, animation=0;

function sizeCanvas(canvas){
  const r=canvas.getBoundingClientRect(), dpr=Math.min(window.devicePixelRatio||1,2);
  const w=Math.max(1,Math.round(r.width*dpr)), h=Math.max(1,Math.round(r.height*dpr));
  if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
  const ctx=canvas.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,r.width,r.height);return {ctx,w:r.width,h:r.height};
}
function resetCrop(canvas){
  const ctx=canvas.getContext('2d');ctx.clearRect(0,0,canvas.width,canvas.height);
  ctx.fillStyle='#0a141b';ctx.fillRect(0,0,canvas.width,canvas.height);
  ctx.fillStyle='#778b99';ctx.font='12px system-ui';ctx.textAlign='center';
  ctx.fillText('Нет кадра',canvas.width/2,canvas.height/2);
}
function setTrackingBadge(label,live){
  const el=$('tracking-badge');el.querySelector('span').textContent=label;el.dataset.live=String(live);
}
function setPlaceholder(title,note){
  $('placeholder').querySelector('strong').textContent=title;
  $('placeholder').querySelector('span:last-child').textContent=note;
  $('placeholder').hidden=false;
}
function currentTime(){return objectUrl?video.currentTime:selectedTime;}
function youtubeAt(t){
  if(!sourceLink)return;
  try{const u=new URL(sourceLink);u.searchParams.set('t',Math.max(0,Math.floor(t))+'s');$('youtube-play').href=u.href;}
  catch{ $('youtube-play').removeAttribute('href'); }
}
function setPosition(t){
  if(!Number.isFinite(t))return;
  if(bounds)t=Math.max(bounds[0],Math.min(t,bounds[1]));
  if(objectUrl&&Number.isFinite(video.duration))video.currentTime=Math.max(0,Math.min(t,video.duration));
  else selectedTime=t;
  youtubeAt(t);render();
}
function resetResult(){
  report=null;bounds=null;selectedTime=0;
  $('download').disabled=true;$('report').textContent='Ожидает загрузки.';
  for(const id of ['visual','acoustic','pauses','research'])$(id).textContent='';
  $('segments').replaceChildren();$('subtitle').textContent='Расшифровка пока отсутствует.';
  $('seek').min=0;$('seek').max=Number.isFinite(video.duration)?video.duration:1;
  drawWave();render();
}
function refreshSource(){
  video.pause();
  if(objectUrl){URL.revokeObjectURL(objectUrl);objectUrl=null;}
  video.removeAttribute('src');video.load();
  video.hidden=true;overlay.hidden=true;$('tracking-badge').hidden=true;$('stage-clock').hidden=true;
  $('play').disabled=true;$('seek').disabled=true;$('youtube-play').hidden=true;sourceLink='';
  setPlaceholder('Загрузите видео','Точки появятся после обработки фрагмента');
  resetResult();
  const file=$('file').files[0];
  if(file){
    objectUrl=URL.createObjectURL(file);video.src=objectUrl;
    setPlaceholder('Загрузка файла','Подготавливаем локальное воспроизведение');
    $('status').textContent='Файл выбран. Запустите анализ.';
  }else if($('youtube').value.trim()){
    setPlaceholder('Видео YouTube','После анализа таймкоды откроют оригинал. Маркеры поверх кадра доступны для локального файла.');
    $('status').textContent='Ссылка выбрана. Запустите анализ.';
  }else $('status').textContent='Выберите файл или ссылку.';
}
$('file').addEventListener('change',()=>{
  if($('file').files[0])$('youtube').value='';
  refreshSource();
});
$('youtube').addEventListener('change',()=>{
  if($('youtube').value.trim())$('file').value='';
  refreshSource();
});
video.addEventListener('loadedmetadata',()=>{
  if(!objectUrl)return;
  const hasVideo=video.videoWidth>0&&video.videoHeight>0;
  video.hidden=!hasVideo;overlay.hidden=!hasVideo;
  $('tracking-badge').hidden=!hasVideo;$('stage-clock').hidden=!hasVideo;
  if(hasVideo)$('placeholder').hidden=true;
  else setPlaceholder('Аудиофайл','Воспроизведение и уровень аудио доступны. Видеокадров нет.');
  $('play').disabled=false;$('seek').disabled=false;
  if(!bounds)$('seek').max=video.duration||1;
  if(bounds) setPosition(bounds[0]);
  render();
});
video.addEventListener('error',()=>{
  if(!objectUrl)return;
  video.hidden=true;overlay.hidden=true;$('tracking-badge').hidden=true;
  $('play').disabled=true;$('seek').disabled=true;
  setPlaceholder('Формат не воспроизводится в браузере','Для просмотра маркеров используйте MP4 (H.264) или WebM.');
});
$('play').onclick=()=>{
  if(video.paused){
    if(bounds&&(video.currentTime<bounds[0]||video.currentTime>=bounds[1]-.03))setPosition(bounds[0]);
    video.play().catch(()=>{$('status').textContent='Не удалось воспроизвести файл в браузере.';});
  }else video.pause();
};
function playbackLoop(){
  render();
  if(!video.paused)animation=requestAnimationFrame(playbackLoop);
}
video.addEventListener('play',()=>{
  $('play').textContent='Ⅱ';$('play').setAttribute('aria-label','Пауза');
  cancelAnimationFrame(animation);animation=requestAnimationFrame(playbackLoop);
});
video.addEventListener('pause',()=>{
  cancelAnimationFrame(animation);$('play').textContent='▶︎';
  $('play').setAttribute('aria-label','Воспроизвести');render();
});
for(const e of ['seeked','seeking','timeupdate','loadeddata','ended'])video.addEventListener(e,render);
$('seek').oninput=()=>setPosition(Number($('seek').value));
$('show-markers').onchange=render;
function drawCrop(canvas, ids, points, selection){
  if(video.readyState<2){resetCrop(canvas);return;}
  const vw=video.videoWidth,vh=video.videoHeight;
  const xy=selection.map(id=>ids.indexOf(id)*2).filter(i=>i>=0).map(i=>[points[i]*vw,points[i+1]*vh]);
  if(!xy.length){resetCrop(canvas);return;}
  const xs=xy.map(p=>p[0]),ys=xy.map(p=>p[1]);
  const cx=(Math.min(...xs)+Math.max(...xs))/2,cy=(Math.min(...ys)+Math.max(...ys))/2;
  let w=Math.max((Math.max(...xs)-Math.min(...xs))*1.3,(Math.max(...ys)-Math.min(...ys))*3,12),h=w/2;
  w=Math.min(w,vw);h=Math.min(h,vh);
  const x=Math.max(0,Math.min(vw-w,cx-w/2)),y=Math.max(0,Math.min(vh-h,cy-h/2));
  const c=canvas.getContext('2d');c.clearRect(0,0,canvas.width,canvas.height);
  try{c.drawImage(video,x,y,w,h,0,0,canvas.width,canvas.height);}catch{resetCrop(canvas);return;}
  if(!$('show-markers').checked)return;
  c.fillStyle='#7be2ca';c.strokeStyle='#10252a';c.lineWidth=1;
  for(const [px,py] of xy){c.beginPath();c.arc((px-x)/w*canvas.width,(py-y)/h*canvas.height,3,0,Math.PI*2);c.fill();c.stroke();}
}
function drawOverlay(track, points){
  if(overlay.hidden)return;
  const {ctx,w,h}=sizeCanvas(overlay);
  if(!points||!$('show-markers').checked)return;
  const r=containRect(w,h,video.videoWidth,video.videoHeight);
  if(!r)return;
  const get=id=>{const i=track.ids.indexOf(id)*2;if(i<0)return null;return [r.x+points[i]*r.width,r.y+points[i+1]*r.height];};
  const dot=(p,rad,color)=>{if(!p)return;ctx.beginPath();ctx.arc(p[0],p[1],rad,0,2*Math.PI);ctx.fillStyle=color;ctx.fill();ctx.strokeStyle='#10222a';ctx.lineWidth=1;ctx.stroke();};
  const line=(ids,color,width)=>{const xy=ids.map(get).filter(Boolean);if(xy.length<2)return;ctx.beginPath();ctx.moveTo(...xy[0]);for(const p of xy.slice(1))ctx.lineTo(...p);ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();};
  ctx.save();ctx.beginPath();ctx.rect(r.x,r.y,r.width,r.height);ctx.clip();
  const teal='#7be2ca',amber='#e9b76e';
  line([33,159,133,145,33],teal,1.15);line([362,386,263,374,362],teal,1.15);
  line([33,263],'#7be2cab0',1);line([61,13,291,14,61],amber,1.4);
  line([70,105],teal,1);line([334,300],teal,1);
  const framePoints=[10,152,234,454].map(get).filter(Boolean);
  if(framePoints.length){
    let l=Math.min(...framePoints.map(p=>p[0]))-10,rr=Math.max(...framePoints.map(p=>p[0]))+10;
    let top=Math.min(...framePoints.map(p=>p[1]))-10,b=Math.max(...framePoints.map(p=>p[1]))+10;
    let len=Math.min(14,(rr-l)*.18,(b-top)*.18);
    ctx.strokeStyle='#7be2cacf';ctx.lineWidth=1.4;
    for(const [x,y,dx,dy] of [[l,top,1,1],[rr,top,-1,1],[l,b,1,-1],[rr,b,-1,-1]]){ctx.beginPath();ctx.moveTo(x+dx*len,y);ctx.lineTo(x,y);ctx.lineTo(x,y+dy*len);ctx.stroke();}
  }
  for(const id of track.ids){const lip=[61,291,13,14].includes(id);dot(get(id),[468,473,13,14,1].includes(id)?3:2,lip?amber:teal);}
  ctx.restore();
}
function drawWave(){
  const {ctx,w,h}=sizeCanvas(wave);
  const tl=report?.timeline;
  if(!tl?.dbfs?.length){
    ctx.fillStyle='#8196a4';ctx.font='12px system-ui';ctx.textAlign='center';
    ctx.fillText(report?.audio_status==='no_audio'?'В файле нет аудиодорожки':'Аудиодорожка появится после анализа',w/2,h/2+4);
    $('timeline-start').textContent=stamp(tl?.start??0,false);$('timeline-end').textContent=stamp(tl?.end??0,false);return;
  }
  $('timeline-start').textContent=stamp(tl.start,false);$('timeline-end').textContent=stamp(tl.end,false);
  const range=tl.end-tl.start;
  if(range<=0)return;
  ctx.fillStyle='#e9b76e27';
  for(const p of report.pauses||[]){
    const l=Math.max(0,(p.start-tl.start)/range*w),rr=Math.min(w,(p.end-tl.start)/range*w);
    if(rr>l)ctx.fillRect(l,0,rr-l,h);
  }
  ctx.strokeStyle='#30414e';ctx.beginPath();ctx.moveTo(0,h/2);ctx.lineTo(w,h/2);ctx.stroke();
  const count=Math.max(1,Math.floor(w/2)), bar=w/count;
  for(let i=0;i<count;i++){
    const first=Math.floor(i/count*tl.dbfs.length),last=Math.max(first+1,Math.ceil((i+1)/count*tl.dbfs.length));
    let peak=-80;
    for(let j=first;j<Math.min(last,tl.dbfs.length);j++)if(Number.isFinite(tl.dbfs[j]))peak=Math.max(peak,tl.dbfs[j]);
    const amplitude=Math.max(1,((peak+80)/80)*(h-10));
    ctx.fillStyle=peak>-50?'#7be2ca':'#385f62';ctx.fillRect(i*bar,h/2-amplitude/2,Math.max(1,bar-1),amplitude);
  }
}
wave.addEventListener('click',e=>{
  const tl=report?.timeline;if(!tl)return;
  const r=wave.getBoundingClientRect();
  setPosition(tl.start+Math.max(0,Math.min(1,(e.clientX-r.left)/r.width))*(tl.end-tl.start));
});
function render(){
  let t=currentTime();
  if(objectUrl&&bounds&&!video.paused&&t>=bounds[1]){
    video.pause();if(t>bounds[1]+.03)video.currentTime=bounds[1];t=bounds[1];
  }
  const end=bounds?.[1]??(Number.isFinite(video.duration)?video.duration:0);
  const start=bounds?.[0]??0;
  $('seek').min=start;$('seek').max=Math.max(start+.01,end);
  $('seek').value=Math.max(start,Math.min(t,end));
  $('clock').textContent=stamp(t)+' / '+stamp(end);
  $('stage-clock').textContent=stamp(t);$('frame-time').textContent=stamp(t);
  const track=report?.visual?.tracking;
  const points=objectUrl&&video.videoWidth&&video.readyState>=2&&bounds&&t>=bounds[0]&&t<=bounds[1]?trackAt(track,t):null;
  drawOverlay(track,points);
  let geo=null;
  if(points){
    setTrackingBadge('ЛИЦО В КАДРЕ',true);
    geo=frameGeometry(track.ids,points,video.videoWidth,video.videoHeight);
    $('frame-note').textContent='MediaPipe: координаты лица в текущем кадре.';
    drawCrop($('eyes-crop'),track.ids,points,[33,133,159,145,362,263,386,374,468,473]);
    drawCrop($('mouth-crop'),track.ids,points,[61,291,13,14]);
  }else{
    const message=busy?'Обработка координат…':!report?'Ожидание анализа':!objectUrl?'Локальный файл нужен для наложения маркеров':!video.videoWidth?'Видеокадры недоступны':!track?'Координаты недоступны':t<start||t>end?'Вне выбранного фрагмента':'Лицо не найдено в кадре';
    setTrackingBadge(message,false);$('frame-note').textContent=message;
    resetCrop($('eyes-crop'));resetCrop($('mouth-crop'));
  }
  $('eye-angle').textContent=geo?(geo.angle>=0?'+':'')+geo.angle.toFixed(1)+'°':'—';
  $('mouth-gap').textContent=geo?geo.mouth.toFixed(1)+'%':'—';
  const db=audioAt(report?.timeline,t);
  $('audio-level').textContent=db===null?'—':db.toFixed(1)+' dBFS';
  $('level-fill').style.width=db===null?'0%':Math.max(0,Math.min(100,(db+80)/80*100))+'%';
  const tl=report?.timeline;
  $('playhead').hidden=!tl||t<tl.start||t>tl.end||tl.end===tl.start;
  if(!$('playhead').hidden)$('playhead').style.left=((t-tl.start)/(tl.end-tl.start)*100)+'%';
  const seg=report?.transcript?.find(s=>t>=s.start&&t<s.end);
  $('subtitle').textContent=seg?.text||(report?'На этой позиции нет распознанной речи.':'Расшифровка пока отсутствует.');
}
function showReport(d){
  report=d;
  const actualEnd=d.timeline?.end??d.end_seconds;
  bounds=[d.start_seconds,Math.max(d.start_seconds,Math.min(actualEnd,objectUrl&&Number.isFinite(video.duration)?video.duration:actualEnd))];
  $('download').disabled=false;
  $('report').textContent=d.report||'';
  $('acoustic').textContent=JSON.stringify(d.acoustic,null,2);
  $('research').textContent=JSON.stringify({schema:d.research?.schema,embeddings:d.embeddings?.status,verification:d.verification},null,2);
  $('visual').textContent=d.visual?.status==='ok'?(d.visual.samples||[]).map(v=>stamp(v.time)+' | лиц: '+v.faces+' | '+(v.face_frames??0)+'/'+(v.frames??0)+' кадров | '+Object.entries(v.blendshapes||{}).sort((a,b)=>b[1].peak-a[1].peak).slice(0,4).map(([k,x])=>k+': '+x.peak.toFixed(2)).join(', ')).join('\n'):'Видеоанализ недоступен: '+(d.visual?.status||'нет данных');
  $('pauses').textContent=(d.pauses||[]).map(p=>stamp(p.start)+' – '+stamp(p.end)).join('\n');
  $('segments').replaceChildren();
  for(const s of d.transcript||[]){
    const p=document.createElement('p'),a=document.createElement('a');
    a.href='#';a.textContent=stamp(s.start,false)+'  ';
    a.onclick=e=>{e.preventDefault();setPosition(s.start);if(sourceLink)$('youtube-play').click();};
    p.append(a,document.createTextNode(s.text));$('segments').append(p);
  }
  if(sourceLink){$('youtube-play').hidden=false;$('seek').disabled=false;}
  setPosition(bounds[0]);drawWave();render();
}
$('download').onclick=()=>{
  if(!report)return;
  const u=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
  const a=document.createElement('a');a.href=u;a.download='veritas-report.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);
};
$('run').onclick=async()=>{
  if(busy)return;
  const f=$('file').files[0],link=$('youtube').value.trim();
  if(!f&&!link){$('status').textContent='Выберите источник.';return;}
  if(f&&link){$('status').textContent='Выберите только один источник.';return;}
  let start,end;
  try{
    ({start,end}=parseTimeRange($('start').value,$('end').value));
    if(f&&f.size>200*1024*1024)throw Error('Максимум 200 МБ.');
    if(f&&Number.isFinite(video.duration)&&start>=video.duration)throw Error('Начало находится за пределами файла.');
  }catch(e){$('status').textContent=e.message;return;}
  video.pause();resetResult();sourceLink=link;busy=true;
  for(const id of ['run','file','youtube','start','end','token'])$(id).disabled=true;
  $('status').textContent='Обработка видео и аудио. Координаты появятся по завершении.';
  render();
  try{
    const form=new FormData();form.append('start_seconds',String(start));
    if(end!==null)form.append('end_seconds',String(end));
    if(link)form.append('youtube_url',link);else form.append('file',f);
    const res=await fetch('/analyze',{method:'POST',headers:{'X-Lab-Token':$('token').value},body:form});
    const d=await res.json();
    if(!res.ok)throw Error(res.status===401?'Введите верный пароль лаборатории.':typeof d.detail==='string'&&d.detail.startsWith('YouTube download unavailable')?'YouTube не отдал видео серверу. Попробуйте другой ролик или загрузите файл.':typeof d.detail==='string'?d.detail:'Не удалось обработать материал.');
    busy=false;showReport(d);
    const detected=d.visual?.tracking?.frames?.some(r=>r[1]);
    $('status').textContent=detected&&f?'Готово. Нажмите ▶, чтобы посмотреть видео с маркерами.':'Готово. '+(link?'Таймкоды доступны в оригинале YouTube.':'Координаты лица не получены.');
  }catch(e){$('status').textContent=e.message;}
  finally{busy=false;for(const id of ['run','file','youtube','start','end','token'])$(id).disabled=false;render();}
};
const ro=new ResizeObserver(()=>{drawWave();render();});ro.observe(wave);ro.observe($('stage'));
drawWave();render();
}
