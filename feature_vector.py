def build_feature_record(acoustic, visual, embeddings):
    import math
    def clean(v):
        return float(v) if isinstance(v,(int,float)) and math.isfinite(v) else None
    features={}
    for name,stats in sorted(acoustic.items()):
        for stat in ('mean','std'):
            features['audio.'+name+'.'+stat]=clean(stats.get(stat))
    samples=visual.get('samples',[])
    names=sorted({k for s in samples for k in s.get('blendshapes',{})})
    for name in names:
        pairs=[(s['blendshapes'][name]['mean'],s.get('face_frames',0),s['blendshapes'][name]['peak']) for s in samples if name in s.get('blendshapes',{}) and s.get('face_frames',0)>0]
        total=sum(p[1] for p in pairs)
        features['face.'+name+'.mean']=clean(sum(p[0]*p[1] for p in pairs)/total) if total else None
        features['face.'+name+'.peak']=clean(max(p[2] for p in pairs)) if pairs else None
    vector=embeddings.get('mean_embedding',[])
    for i in range(512):
        features[f'resnet.{i:03d}']=clean(vector[i]) if len(vector)==512 else None
    return {'schema':'veritas-descriptive-v1','features':features,'available_count':sum(v is not None for v in features.values()),'expected_count':650,'complete':len(features)==650 and all(v is not None for v in features.values()),'note':'Independent descriptive schema; not compatible with DeceptiLens weights. No deception inference.'}
