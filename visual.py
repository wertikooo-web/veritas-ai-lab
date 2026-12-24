def analyze_visual(path, seek, duration, offset):
    import cv2
    import mediapipe as mp
    import numpy as np
    cap=cv2.VideoCapture(str(path))
    samples=[]
    previous=None
    try:
        if not cap.isOpened(): return {'status':'no_video','samples':[]}
        with mp.solutions.face_mesh.FaceMesh(static_image_mode=True,max_num_faces=2) as face, mp.solutions.pose.Pose(static_image_mode=True,model_complexity=0) as pose:
            for sec in range(0,min(1800,int(duration)+1),2):
                if sec>=duration: break
                cap.set(cv2.CAP_PROP_POS_MSEC,(seek+sec)*1000)
                ok,frame=cap.read()
                if not ok: break
                frame=cv2.resize(frame,(480,max(1,round(frame.shape[0]*480/frame.shape[1]))))
                rgb=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
                faces=face.process(rgb).multi_face_landmarks or []
                body=pose.process(rgb).pose_landmarks
                motion=None
                if len(faces)==1:
                    points=np.array([(p.x,p.y) for p in faces[0].landmark])
                    if previous is not None: motion=round(float(np.linalg.norm(points-previous,axis=1).mean()),5)
                    previous=points
                else: previous=None
                samples.append({'time':round(offset+sec,2),'faces':len(faces),'pose_visible':body is not None,'face_landmark_displacement':motion})
        return {'status':'ok' if samples else 'no_frames','sample_interval_seconds':2,'samples':samples,'note':'Landmark displacement includes head and camera motion; no inference of emotion or deception.'}
    finally: cap.release()
