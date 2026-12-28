import os
import subprocess
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import app

def test_youtube_error_is_actionable_and_authenticated():
    client=TestClient(app)
    data={'youtube_url':'https://www.youtube.com/watch?v=WGtay4p2xoI','start_seconds':'15','end_seconds':'44'}
    error=subprocess.CalledProcessError(1,['yt-dlp'],stderr=b'No supported JavaScript runtime could be found; Requested format is not available')
    with patch.dict(os.environ,{'LAB_TOKEN':'test-only'}),patch('youtube_ingest.subprocess.run',side_effect=error) as run:
        assert client.post('/analyze',data=data).status_code==401
        run.assert_not_called()
        response=client.post('/analyze',data=data,headers={'X-Lab-Token':'test-only'})
        assert response.status_code==422
        assert 'формат YouTube' in response.json()['detail']
        assert 'test-only' not in response.text
        run.assert_called_once()
