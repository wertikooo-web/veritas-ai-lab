from fastapi.testclient import TestClient
from app import app
client=TestClient(app)
def test_health():
    assert client.get('/health').json()=={'status':'ok'}
def test_home():
    assert 'VERITAS' in client.get('/').text
def test_missing_file():
    assert client.post('/analyze').status_code==422

def test_youtube_urls():
    from app import youtube_id
    assert youtube_id('https://youtu.be/dQw4w9WgXcQ')=='dQw4w9WgXcQ'
    assert youtube_id('https://www.youtube.com/watch?v=dQw4w9WgXcQ')=='dQw4w9WgXcQ'
    assert youtube_id('https://youtube.com.evil.test/watch?v=dQw4w9WgXcQ') is None
    assert youtube_id('https://127.0.0.1/') is None
