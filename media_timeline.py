"""Compact waveform of measured audio levels for synchronized playback."""

def audio_timeline(y, sr, offset):
    import numpy as np
    if sr <= 0:
        raise ValueError("Invalid sample rate")
    hop=max(1,round(sr/10))
    signal=np.asarray(y,dtype=np.float64).reshape(-1)
    levels=[]
    for i in range(0,len(signal),hop):
        window=signal[i:i+hop]
        rms=float(np.sqrt(np.mean(np.square(window))))
        levels.append(round(max(-80.0,min(0.0,20*np.log10(max(rms,1e-4)))),1) if np.isfinite(rms) else None)
    return {'start':float(offset),'step':hop/sr,'end':float(offset)+len(signal)/sr,'dbfs':levels}
