def extract_embeddings(path, seek, duration):
    import cv2
    import torch
    from PIL import Image
    from torchvision.models import resnet18, ResNet18_Weights
    weights=ResNet18_Weights.DEFAULT
    model=resnet18(weights=weights)
    model.fc=torch.nn.Identity()
    model.eval()
    transform=weights.transforms()
    cap=cv2.VideoCapture(str(path))
    vectors=[]
    try:
        with torch.inference_mode():
            for sec in range(0,min(1800,int(duration)+1),5):
                if sec>=duration: break
                cap.set(cv2.CAP_PROP_POS_MSEC,(seek+sec)*1000)
                ok,frame=cap.read()
                if not ok: break
                image=Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
                vectors.append(model(transform(image).unsqueeze(0))[0])
        if not vectors: return {'status':'no_frames'}
        return {'status':'ok','frames':len(vectors),'dimensions':512,'mean_embedding':torch.stack(vectors).mean(0).tolist(),'note':'Generic visual features include background and camera properties; not a deception score.'}
    finally: cap.release()
