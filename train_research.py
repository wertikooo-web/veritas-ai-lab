"""Offline research only: evaluate on consented, labeled experimental data."""
import argparse
import json
import numpy as np
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.metrics import balanced_accuracy_score, f1_score, confusion_matrix

def evaluate(rows):
    if any(r.get('schema')!='veritas-descriptive-v1' for r in rows):
        raise ValueError('Unexpected feature schema')
    keys=sorted(set().union(*(r['features'] for r in rows)))
    x=np.array([[r['features'].get(k) for k in keys] for r in rows],dtype=float)
    y=np.array([r['label'] for r in rows])
    groups=np.array([r['participant_id'] for r in rows])
    if set(y)!={0,1} or len(set(groups))<10 or any(not str(g).strip() for g in groups):
        raise ValueError('Need binary experimental labels and at least 10 participants')
    models={
        'svm':lambda:make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),SVC(class_weight='balanced')),
        'random_forest':lambda:make_pipeline(SimpleImputer(strategy='median'),RandomForestClassifier(n_estimators=200,class_weight='balanced',random_state=42,n_jobs=2)),
        'gradient_boosting':lambda:HistGradientBoostingClassifier(random_state=42),
    }
    splits=list(StratifiedGroupKFold(n_splits=5,shuffle=True,random_state=42).split(x,y,groups))
    if any(len(set(y[a]))!=2 or len(set(y[b]))!=2 for a,b in splits):
        raise ValueError('Both classes required in every train/test fold')
    result={}
    for name,factory in models.items():
        folds=[]
        for train,test in splits:
            model=factory()
            model.fit(x[train],y[train])
            pred=model.predict(x[test])
            folds.append({'balanced_accuracy':float(balanced_accuracy_score(y[test],pred)),'macro_f1':float(f1_score(y[test],pred,average='macro')),'confusion_matrix':confusion_matrix(y[test],pred,labels=[0,1]).tolist()})
        result[name]={'folds':folds,'mean_balanced_accuracy':float(np.mean([f['balanced_accuracy'] for f in folds]))}
    return {'participants':len(set(groups)),'samples':len(rows),'models':result,'note':'Experimental labels only; not validated for real-world deception or individual judgments.'}

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('dataset',help='JSONL records with schema, features, participant_id and experimental label')
    args=p.parse_args()
    with open(args.dataset,encoding='utf-8') as f:
        rows=[json.loads(line) for line in f if line.strip()]
    print(json.dumps(evaluate(rows),indent=2))
