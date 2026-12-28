"""Offline contract tests. Does not open a browser."""
import os,tempfile
from unittest.mock import patch
from pathlib import Path
from fastapi.testclient import TestClient
os.environ.update(RUNNER_KEY='a'*64, DEMO_PASSWORD='dummy')
import main
client=TestClient(main.app)
assert client.get('/health').json()=={'status':'ok'}
def send(**body):
    return client.post('/run',json=body,headers={'X-Runner-Key':'a'*64})
assert client.post('/run',json={'suite':'full'}).status_code==401
assert send(suite='full',url='x').status_code==422
assert send(suite='unknown').status_code==422
with main.lock: assert send(suite='full').status_code==409
with tempfile.TemporaryDirectory() as tmp, patch.object(main,'root',Path(tmp)),patch.object(main,'sync_playwright'),patch.object(main,'attempt') as a:
    for suite,statuses,want in [('smoke',['FAIL','PASS'],'FLAKY'),('check',['FAIL','FAIL'],'FAIL'),('full',['PASS']*11,'PASS'),('smoke',['ERROR','ERROR'],'ERROR')]:
        a.side_effect=[dict(status=s) for s in statuses]
        d=send(suite=suite).json()
        assert d['counts'][want]==len(d['results'])==(11 if suite=='full' else 1)
        assert d['ok']==(want=='PASS')
        assert (Path(tmp)/d['run_id']/'result.json').is_file()
print('Offline API and retry checks passed')
