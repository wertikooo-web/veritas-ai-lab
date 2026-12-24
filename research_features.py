def acoustic_descriptors(y,sr):
    import numpy as np
    import librosa
    arrays={
        **{'mfcc_'+str(i+1):a for i,a in enumerate(librosa.feature.mfcc(y=y,sr=sr,n_mfcc=13))},
        'zero_crossing_rate':librosa.feature.zero_crossing_rate(y)[0],
        'rms':librosa.feature.rms(y=y)[0],
        'spectral_centroid':librosa.feature.spectral_centroid(y=y,sr=sr)[0],
        'spectral_bandwidth':librosa.feature.spectral_bandwidth(y=y,sr=sr)[0],
    }
    return {k:{'mean':float(np.mean(a)),'std':float(np.std(a))} for k,a in arrays.items()}
