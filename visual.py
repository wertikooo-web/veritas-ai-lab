"""Observable face geometry and timestamped landmarks for the video monitor."""

# Stable MediaPipe Face Landmarker indices, in the same order in every frame.
TRACK_IDS = (10, 152, 234, 454, 33, 133, 159, 145, 362, 263, 386, 374,
             1, 61, 291, 13, 14, 70, 105, 334, 300, 468, 473)

def landmark_points(landmarks):
    """Return normalized image coordinates (no identity or emotion inference)."""
    import math
    if not landmarks or len(landmarks) <= max(TRACK_IDS):
        return None
    points = []
    for i in TRACK_IDS:
        p = landmarks[i]
        if not math.isfinite(p.x) or not math.isfinite(p.y):
            return None
        # Landmarks can be outside the image when a face is partially cropped.
        points.extend((round(float(p.x), 5), round(float(p.y), 5)))
    return points


def analyze_visual(path, seek, duration, offset):
    import cv2, os
    import mediapipe as mp
    import numpy as np
    from mediapipe.tasks import python
    from mediapipe.tasks.python import vision
    cap=cv2.VideoCapture(str(path))
    samples=[]
    track=[]
    try:
        if not cap.isOpened(): return {'status':'no_video','samples':[]}
        fps=cap.get(cv2.CAP_PROP_FPS)
        if not np.isfinite(fps) or fps<=0: return {'status':'invalid_fps','samples':[]}
        stride=max(1,round(fps/15))
        # Use the reported decoded timestamp when available, with a nominal
        # frame-clock fallback for decoders that do not report it.
        cap.set(cv2.CAP_PROP_POS_MSEC,seek*1000)
        options=vision.FaceLandmarkerOptions(base_options=python.BaseOptions(model_asset_path=os.getenv('FACE_MODEL_PATH','/app/face_landmarker.task')),running_mode=vision.RunningMode.VIDEO,num_faces=1,output_face_blendshapes=True)
        bucket=[]; index=0; last_ms=-1; last_sec=-1.0
        frame_size=None
        def summarize(items, sec, body):
            valid=[b for b in items if b]
            keys=sorted({k for b in valid for k in b})
            summary={k:{'mean':round(float(np.mean([b[k] for b in valid if k in b])),4),'peak':round(max(b[k] for b in valid if k in b),4)} for k in keys}
            return {'time':round(offset+sec,3),'faces':int(bool(valid)),'pose_visible':body,'face_landmark_displacement':None,'blendshapes':summary,'frames':len(items),'face_frames':len(valid)}
        with vision.FaceLandmarker.create_from_options(options) as face, mp.solutions.pose.Pose(static_image_mode=True,model_complexity=0) as pose:
            while index/fps<duration:
                ok=cap.grab()
                if not ok: break
                n=index; index+=1
                if n%stride: continue
                ok,frame=cap.retrieve()
                if not ok: continue
                stamp=cap.get(cv2.CAP_PROP_POS_MSEC)/1000-seek
                sec=stamp if np.isfinite(stamp) and stamp>=0 and stamp>last_sec and abs(stamp-n/fps)<1 else n/fps
                if sec<=last_sec or sec>=duration: continue
                last_sec=sec
                if frame_size is None: frame_size=[int(frame.shape[1]),int(frame.shape[0])]
                frame=cv2.resize(frame,(480,max(1,round(frame.shape[0]*480/frame.shape[1]))))
                rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
                ms=max(last_ms+1,round(sec*1000));last_ms=ms
                result=face.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb),ms)
                points=landmark_points(result.face_landmarks[0]) if result.face_landmarks else None
                # Empty frames are explicit so the UI never freezes a face
                # overlay across a cut, occlusion or an absent detection.
                track.append([round(offset+sec,3),points])
                shapes={v.category_name:float(v.score) for v in result.face_blendshapes[0]} if result.face_blendshapes else {}
                bucket.append(shapes)
                if len(bucket)>=max(1,round(fps/stride)) or sec+stride/fps>=duration:
                    body=pose.process(rgb).pose_landmarks
                    samples.append(summarize(bucket,sec,body is not None))
                    bucket=[]
            if bucket:
                samples.append(summarize(bucket,max(0,last_sec),None))
        return {'status':'ok' if samples else 'no_frames','sample_fps':round(fps/stride,2),'samples':samples,
                'tracking':{'version':1,'ids':list(TRACK_IDS),'frames':track,'frame_size':frame_size,
                            'max_gap_seconds':round(max(.12,1.8*stride/fps),3)},
                'note':'Landmarks and blendshapes describe facial geometry, not emotions or deception. Single-face mode may switch subjects.'}
    finally: cap.release()
