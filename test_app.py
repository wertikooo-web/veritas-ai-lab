from fastapi.testclient import TestClient
from app import app
client=TestClient(app)
def test_health():
    assert client.get('/health').json()=={'status':'ok'}
def test_home():
    assert 'VERITAS' in client.get('/').text
def test_missing_file():
    assert client.post('/analyze').status_code==422
