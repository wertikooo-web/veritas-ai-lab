def analyze_visual(path, seek, duration, offset):
    import cv2, os
    import mediapipe as mp
    import numpy as np
    from mediapipe.tasks import python
    from mediapipe.tasks.python import vision
    cap=cv2.VideoCapture(str(path))
    samples=[]
    try:
        if not cap.isOpened(): return {'status':'no_video','samples':[]}
        fps=cap.get(cv2.CAP_PROP_FPS)
        if not np.isfinite(fps) or fps<=0: return {'status':'invalid_fps','samples':[]}
        stride=max(1,round(fps/15))
        cap.set(cv2.CAP_PROP_POS_MSEC,seek*1000)
        options=vision.FaceLandmarkerOptions(base_options=python.BaseOptions(model_asset_path=os.getenv('FACE_MODEL_PATH','/app/face_landmarker.task')),running_mode=vision.RunningMode.VIDEO,num_faces=1,output_face_blendshapes=True)
        bucket=[]; previous=None; index=0; last_ms=-1
        with vision.FaceLandmarker.create_from_options(options) as face, mp.solutions.pose.Pose(static_image_mode=True,model_complexity=0) as pose:
            while index/fps<duration:
                ok=cap.grab()
                if not ok: break
                n=index; index+=1
                if n%stride: continue
                ok,frame=cap.retrieve()
                if not ok: continue
                sec=n/fps
                frame=cv2.resize(frame,(480,max(1,round(frame.shape[0]*480/frame.shape[1]))))
                rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
                ms=max(last_ms+1,round(sec*1000));last_ms=ms
                result=face.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb),ms)
                shapes={v.category_name:float(v.score) for v in result.face_blendshapes[0]} if result.face_blendshapes else {}
                bucket.append(shapes)
                if len(bucket)>=max(1,round(fps/stride)) or sec+stride/fps>=duration:
                    valid=[b for b in bucket if b]
                    keys=sorted({k for b in valid for k in b})
                    summary={k:{'mean':round(float(np.mean([b[k] for b in valid if k in b])),4),'peak':round(max(b[k] for b in valid if k in b),4)} for k in keys}
                    body=pose.process(rgb).pose_landmarks
                    samples.append({'time':round(offset+sec,2),'faces':int(bool(valid)),'pose_visible':body is not None,'face_landmark_displacement':None,'blendshapes':summary,'frames':len(bucket),'face_frames':len(valid)})
                    bucket=[]
            if bucket:
                valid=[b for b in bucket if b];keys=sorted({k for b in valid for k in b})
                samples.append({'time':round(offset+max(0,index-1)/fps,2),'faces':int(bool(valid)),'pose_visible':None,'face_landmark_displacement':None,'blendshapes':{k:{'mean':round(float(np.mean([b[k] for b in valid if k in b])),4),'peak':round(max(b[k] for b in valid if k in b),4)} for k in keys},'frames':len(bucket),'face_frames':len(valid)})
        return {'status':'ok' if samples else 'no_frames','sample_fps':round(fps/stride,2),'samples':samples,'note':'Blendshape scores describe facial geometry, not emotions or deception. Single-face mode may switch subjects.'}
    finally: cap.release()
