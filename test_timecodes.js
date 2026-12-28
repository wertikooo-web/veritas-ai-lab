const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const script=fs.readFileSync('index.html','utf8').match(/<script>([\s\S]*?)<\/script>/)[1];
const nodes=new Map();
function get(id){if(!nodes.has(id))nodes.set(id,{value:'',files:[],disabled:false,textContent:'',replaceChildren(){}});return nodes.get(id);}
let requests=[];
const ctx=vm.createContext({document:{getElementById:get},FormData,fetch:async(url,opt)=>{requests.push([url,Object.fromEntries(opt.body)]);return{ok:false,status:401,json:async()=>({detail:'Invalid lab token'})};}});
vm.runInContext(script,ctx);
async function test(){
  get('youtube').value='https://www.youtube.com/watch?v=WGtay4p2xol';
  for(const value of ['до конца',' ДО  КОНЦА ','','до конца видео']){
    get('start').value='00:15';get('end').value=value;
    await get('run').onclick();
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
  assert.match(get('status').textContent,/Начало/);
  assert.equal(requests.length,n);
  console.log('Legacy YouTube timecode regression: passed');
}
test().catch(e=>{console.error(e);process.exitCode=1});
