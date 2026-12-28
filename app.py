import os,json,tempfile,subprocess
from pathlib import Path
from fastapi import FastAPI,UploadFile,File,HTTPException,Header,Form,Request
from starlette.concurrency import run_in_threadpool
from semantic import capability, prepare_transcript, analyze_transcript, InvalidTranscript, MAX_REQUEST_BYTES
import secrets,re
from urllib.parse import urlparse,parse_qs

def youtube_id(url):
    try:
        p=urlparse(url)
        if p.scheme!='https' or p.username or p.password or p.port: return None
        if p.hostname=='youtu.be': v=p.path.strip('/')
        elif p.hostname in ('youtube.com','www.youtube.com','m.youtube.com'):
            v=parse_qs(p.query).get('v',[''])[0] if p.path=='/watch' else (p.path.split('/')[2] if re.fullmatch(r'/(shorts|live)/[^/]+',p.path) else '')
        else: return None
        return v if re.fullmatch(r'[A-Za-z0-9_-]{11}',v) else None
    except ValueError: return None

from fastapi.responses import HTMLResponse
app=FastAPI()
@app.get('/',response_class=HTMLResponse)
def home(): return Path(__file__).with_name('index.html').read_text()
@app.get('/health')
def health(): return {'status':'ok'}
@app.post('/analyze-claims')
async def analyze_claims(request:Request, x_lab_token:str=Header(default='')):
    token=os.getenv('LAB_TOKEN')
    if not token: raise HTTPException(503,'Пароль лаборатории не настроен')
    if not secrets.compare_digest(token,x_lab_token): raise HTTPException(401,'Invalid lab token')
    # Limit actual streamed bytes, regardless of the declared Content-Length.
    body=bytearray()
    async for chunk in request.stream():
        if len(body)+len(chunk)>MAX_REQUEST_BYTES:
            raise HTTPException(413,'Стенограмма превышает допустимый размер')
        body.extend(chunk)
    try:
        payload=json.loads(body)
    except (ValueError, UnicodeError, RecursionError):
        raise HTTPException(422,'Некорректный JSON') from None
    if not isinstance(payload,dict) or set(payload)!={'transcript','consent'} or payload.get('consent') is not True:
        raise HTTPException(422,'Нужно подтвердить передачу расшифровки в OpenAI')
    try:
        rows,total=prepare_transcript(payload['transcript'])
    except InvalidTranscript as exc:
        raise HTTPException(422,str(exc)) from None
    return await run_in_threadpool(analyze_transcript,rows,total)

@app.post('/analyze')
def analyze(file:UploadFile|None=File(None), youtube_url:str=Form(''), start_seconds:float=Form(0), end_seconds:float|None=Form(None), x_lab_token:str=Header(default='')):
    token=os.getenv('LAB_TOKEN')
    if os.getenv('RAILWAY_ENVIRONMENT') and not token: raise HTTPException(503,'LAB_TOKEN not configured')
    if token and not secrets.compare_digest(token,x_lab_token): raise HTTPException(401,'Invalid lab token')
    import math
    if not math.isfinite(start_seconds) or start_seconds<0 or (end_seconds is not None and (not math.isfinite(end_seconds) or end_seconds<=start_seconds or end_seconds-start_seconds>1800)): raise HTTPException(422,'Invalid time range; maximum 30 minutes')
    duration=end_seconds-start_seconds if end_seconds is not None else 1800
    with tempfile.TemporaryDirectory() as d:
        src=Path(d)/'input'; wav=Path(d)/'audio.wav'
        if youtube_url:
            vid=youtube_id(youtube_url)
            if not vid or file: raise HTTPException(422,'Provide one valid YouTube URL or file')
            try:
                from youtube_ingest import download_youtube_fragment, YoutubeDownloadError
                download_youtube_fragment(vid,start_seconds,duration,src)
            except YoutubeDownloadError as exc:
                raise HTTPException(422,str(exc)) from None
            except ValueError:
                raise HTTPException(422,'Invalid YouTube fragment range') from None
        elif file:
            with src.open('wb') as f:
                total=0
                while chunk:=file.file.read(1024*1024):
                    total+=len(chunk)
                    if total>200*1024*1024: raise HTTPException(413,'Maximum 200 MB')
                    f.write(chunk)
        else: raise HTTPException(422,'Provide a file or YouTube URL')
        try: subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(0 if youtube_url else start_seconds),'-i',str(src),'-t',str(duration),'-vn','-ac','1','-ar','16000',str(wav)],check=True,timeout=180)
        except (subprocess.SubprocessError,OSError): raise HTTPException(400,'Audio extraction failed')
        from faster_whisper import WhisperModel
        model=WhisperModel(os.getenv('WHISPER_MODEL','small'),device='cpu',compute_type='int8')
        segments,_=model.transcribe(str(wav),vad_filter=True)
        transcript=[dict(start=round(s.start+start_seconds,2),end=round(s.end+start_seconds,2),text=s.text.strip()) for s in segments]
        import librosa
        y,sr=librosa.load(str(wav),sr=16000)
        from research_features import acoustic_descriptors
        acoustic=acoustic_descriptors(y,sr)
        intervals=librosa.effects.split(y,top_db=35)
        pauses=[dict(start=round(a[1]/sr+start_seconds,2),end=round(b[0]/sr+start_seconds,2)) for a,b in zip(intervals,intervals[1:]) if (b[0]-a[1])/sr>=2]
        from visual import analyze_visual
        try:
            visual=analyze_visual(src,0 if youtube_url else start_seconds,duration,start_seconds)
        except Exception:
            visual={'status':'unavailable','samples':[]}
        embeddings={'status':'disabled'}
        if os.getenv('ENABLE_RESNET')=='1':
            try:
                from visual_embeddings import extract_embeddings
                embeddings=extract_embeddings(src,0 if youtube_url else start_seconds,duration)
            except Exception:
                embeddings={'status':'unavailable'}
        from feature_vector import build_feature_record
        research=build_feature_record(acoustic,visual,embeddings)
        # Media processing never automatically sends data to a paid API.
        report='Локальная обработка завершена. Смысловой анализ запускается отдельно.'
        return dict(research=research,embeddings=embeddings,acoustic=acoustic,visual=visual,transcript=transcript,pauses=pauses,report=report,semantic=capability(),verification='External verification not connected',limit_seconds=1800,start_seconds=start_seconds,end_seconds=start_seconds+duration)
