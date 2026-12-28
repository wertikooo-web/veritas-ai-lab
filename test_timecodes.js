const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const script=fs.readFileSync('index.html','utf8').match(/<script>([\s\S]*?)<\/script>/)[1];
const nodes=new Map();
function el(tag='div'){return {tag,value:'',files:[],hidden:true,open:false,disabled:false,textContent:'',children:[],append(...children){this.children.push(...children)},replaceChildren(){this.children=[]}};}
function get(id){if(!nodes.has(id))nodes.set(id,el());return nodes.get(id);}
let requests=[],reply={ok:false,status:401,detail:'Invalid lab token'};
const ctx=vm.createContext({document:{getElementById:get,createElement:el},URL,FormData,fetch:async(url,opt)=>{requests.push([url,typeof opt.body==='string'?JSON.parse(opt.body):Object.fromEntries(opt.body)]);return{ok:reply.ok,status:reply.status,json:async()=>reply.ok?reply.payload:{detail:reply.detail}};}});
vm.runInContext(script,ctx);
async function test(){
  get('youtube').value='https://www.youtube.com/watch?v=WGtay4p2xoI';
  for(const value of ['до конца',' ДО  КОНЦА ','','до конца видео']){
    get('start').value='00:15';get('end').value=value;await get('run').onclick();
    assert.deepEqual(requests.at(-1),['/analyze',{start_seconds:'15',youtube_url:get('youtube').value}]);
    assert.match(get('status').textContent,/пароль лаборатории/);
  }
  get('end').value='00:45';await get('run').onclick();
  assert.equal(requests.at(-1)[1].end_seconds,'45');
  const n=requests.length;
  for(const value of ['00:99','00:14','31:00','abc']){
    get('end').value=value;await get('run').onclick();assert.equal(requests.length,n);assert.ok(get('status').textContent);
  }
  get('start').value='abc';get('end').value='';await get('run').onclick();
  assert.match(get('status').textContent,/Начало/);assert.equal(requests.length,n);
  console.log('Legacy YouTube timecode regression: passed');
  get('start').value='00:15';get('end').value='00:44';
  const payload={start_seconds:15,end_seconds:44,transcript:[{start:15.25,end:17.5,text:'Проверочная реплика <img onerror=alert(1)>'},{start:21,end:25,text:'Вторая реплика'}],
   pauses:[{start:17.5,end:21}],visual:{status:'ok',samples:[{frames:10,face_frames:8},{frames:10,face_frames:7}]},
   acoustic:{rms:{mean:.172},spectral_centroid:{mean:1039.7},mfcc_1:{mean:1}},research:{schema:'veritas-descriptive-v1',available_count:35,expected_count:650},embeddings:{status:'disabled'},
   report:'Локальная обработка завершена. Анализ утверждений через API пока отключён.',verification:'External verification not connected'};
  reply={ok:true,status:200,payload};await get('run').onclick();
  assert.equal(get('metrics').hidden,false);
  assert.equal(get('technical').open,false);
  assert.equal(get('range-metric').textContent,'00:15–00:44');
  assert.equal(get('face-metric').textContent,'75%');
  assert.equal(get('speech-metric').textContent,'2');
  assert.equal(get('pause-metric').textContent,'1');
  assert.match(get('report').textContent,/API OpenAI/);
  assert.match(get('verification').textContent,/не подключён/);
  assert.equal(get('segments').children.length,2);
  assert.equal(get('segments').children[0].children[1].textContent,payload.transcript[0].text);
  assert.match(get('segments').children[0].children[0].href,/t=15s/);
  assert.match(get('audio-summary').textContent,/RMS/);
  assert.equal(get('download').disabled,false);
  assert.deepEqual(JSON.parse(get('acoustic').textContent),payload.acoustic);
  // The paid API is separate, opt-in, and never runs on a normal media request.
  reply.payload={...payload,semantic:{status:'not_requested',model:'gpt-5-mini'}};
  await get('run').onclick();
  assert.equal(get('semantic-consent').disabled,false);
  assert.equal(get('semantic-run').disabled,true);
  const before=requests.length;
  await get('semantic-run').onclick();assert.equal(requests.length,before);
  get('semantic-consent').checked=true;get('semantic-consent').onchange();
  assert.equal(get('semantic-run').disabled,false);
  const evidence={id:1,...payload.transcript[0]};
  const semantic={status:'ok',model:'gpt-5-mini',summary:'Проверочная сводка',claims:[{claim:'Проверяемое утверждение',evidence,why_check:'Сверить данные',question:'Какие данные?',source_type:'Отчёт'}],contradictions:[],questions:['Как проверить?'],coverage:{analyzed_segments:2,total_segments:2,partial:false},verification:'not_performed'};
  reply.payload=semantic;
  await get('semantic-run').onclick();
  assert.deepEqual(requests.at(-1),['/analyze-claims',{transcript:payload.transcript,consent:true}]);
  assert.equal(get('report').textContent,semantic.summary);
  assert.equal(get('claims-list').children.length,1);
  assert.equal(get('semantic-results').hidden,false);
  assert.equal(get('questions-list').children[0].textContent,'Как проверить?');
  assert.equal(get('segments').children.length,2);
  assert.equal(vm.runInContext('lastReport.semantic.status',ctx),'ok');
  assert.equal(get('download').disabled,false);
  // Provider failure must not clear the transcript or replace a successful report.
  reply.payload={status:'provider_limit',message:'Лимит API'};
  await get('semantic-run').onclick();
  assert.match(get('semantic-status').textContent,/Лимит API/);
  assert.equal(get('segments').children.length,2);
  assert.equal(get('download').disabled,false);
  assert.equal(get('report').textContent,semantic.summary);
  console.log('Opt-in semantic report: passed (grounded UI, separate request, error preservation)');
  // Absent measurements cannot turn into false positive percentages.
  reply.payload={...payload,visual:{status:'no_video',samples:[]},transcript:[],pauses:[],acoustic:{}};
  await get('run').onclick();
  assert.equal(get('face-metric').textContent,'—');
  assert.match(get('transcript-note').textContent,/не распознал речь/);
  assert.match(get('audio-summary').textContent,/отсутствуют/);
  // An unsuccessful retry clears previous values and disables export.
  reply={ok:false,status:401,detail:'Invalid lab token'};await get('run').onclick();
  assert.equal(get('metrics').hidden,true);
  assert.equal(get('download').disabled,true);
  assert.equal(get('segments').children.length,0);
  console.log('Readable report fixture: passed (synthetic API response, unavailable modules, safe transcript, and error reset)');
}
test().catch(e=>{console.error(e);process.exitCode=1});
