import math
from types import SimpleNamespace
from visual import TRACK_IDS, landmark_points

def test_landmark_order_and_missing():
    assert landmark_points([]) is None
    points=[SimpleNamespace(x=i/500,y=i/1000) for i in range(478)]
    result=landmark_points(points)
    assert len(result)==2*len(TRACK_IDS)
    assert result[:2]==[.02,.01]
    assert result[-2:]==[.946,.473]
    points[10].x=float('nan')
    assert landmark_points(points) is None

def test_audio_waveform_measured():
    # Numpy already required by the inference container, optional in smoke.
    import pytest
    np=pytest.importorskip('numpy')
    from media_timeline import audio_timeline
    d=audio_timeline(np.r_[np.zeros(1600),np.full(1600,.1),np.ones(800)],16000,4)
    assert d['start']==4 and d['step']==.1 and d['end']==4.25
    assert d['dbfs']==[-80.,-20.,0.]

def test_monitor_assets():
    from fastapi.testclient import TestClient
    from app import app
    c=TestClient(app)
    assert 'id="overlay"' in c.get('/').text
    assert c.get('/monitor.js').status_code==200
    assert c.get('/monitor.css').status_code==200
