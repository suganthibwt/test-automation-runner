import os,secrets,time,json,threading,uuid
from pathlib import Path
from typing import Literal
from fastapi import FastAPI,Header,HTTPException
from pydantic import BaseModel,ConfigDict
from playwright.sync_api import sync_playwright
import sauce
import plan
from pydantic import Field

KEY=os.environ['RUNNER_KEY']
if len(KEY)<32 or not os.environ['DEMO_PASSWORD']: raise RuntimeError('Check environment')
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
lock=threading.Lock()
root=Path('/tmp/evidence')
class Job(BaseModel):
    model_config=ConfigDict(extra='forbid')
    suite: Literal['smoke','full','check']
@app.get('/health')
def health(): return {'status':'ok'}
def attempt(browser,case,folder,n):
    log=[]
    result={'attempt':n,'steps':log,'screenshot':None}
    ctx=browser.new_context(service_workers='block')
    try:
        page=ctx.new_page()
        page.set_default_timeout(6000)
        try:
            sauce.run(page,case,log)
            result.update(status='PASS',actual='All listed checks passed')
        except Exception as exc:
            message=str(exc).replace(os.environ['DEMO_PASSWORD'],'[hidden]').replace(KEY,'[hidden]')
            result.update(status='FAIL' if isinstance(exc,AssertionError) else 'ERROR',
                          actual=type(exc).__name__+' '+message[:450])
            try:
                image=folder/f'{case}-{n}.png'
                page.screenshot(path=str(image),timeout=4000,mask=[page.locator('input')])
                result['screenshot']=image.name
            except Exception: result['capture_error']=True
        return result
    finally: ctx.close()
def execute(browser,suite,folder):
    ids={'smoke':['TC01'],'check':['CHECK'],'full':[k for k in sauce.CASES if k!='CHECK']}[suite]
    rows=[]
    for case in ids:
        attempts=[attempt(browser,case,folder,1)]
        if attempts[0]['status']!='PASS': attempts.append(attempt(browser,case,folder,2))
        status=attempts[-1]['status']
        if len(attempts)>1 and status=='PASS': status='FLAKY'
        rows.append(dict(id=case,expected=sauce.CASES[case],status=status,attempts=attempts))
    counts={s:sum(r['status']==s for r in rows) for s in ('PASS','FAIL','FLAKY','ERROR')}
    return dict(run_id=folder.name,suite=suite,ok=counts['PASS']==len(ids),counts=counts,results=rows)
@app.post('/run')
def start(job:Job,x_runner_key:str=Header(default='')):
    if not secrets.compare_digest(x_runner_key.encode(),KEY.encode()): raise HTTPException(401,'Invalid key')
    if not lock.acquire(False): raise HTTPException(409,'Busy')
    try:
        t=time.monotonic()
        folder=root/uuid.uuid4().hex
        folder.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            data=execute(browser,job.suite,folder)
            browser.close()
        data['seconds']=round(time.monotonic()-t,2)
        (folder/'result.json').write_text(json.dumps(data,indent=2))
        return data
    finally: lock.release()

# ---------- generic endpoints: no site-specific code ----------
class ExploreJob(BaseModel):
    model_config=ConfigDict(extra='forbid')
    url: str
    max_pages: int=5
class PlanCase(BaseModel):
    model_config=ConfigDict(extra='forbid')
    id: str=Field(max_length=40)
    title: str=Field(default='',max_length=200)
    steps: list[dict]=Field(max_length=40)
class PlanJob(BaseModel):
    model_config=ConfigDict(extra='forbid')
    base_url: str
    tests: list[PlanCase]=Field(max_length=20)
    allow_submit: bool=False
def auth(key):
    if not secrets.compare_digest(key.encode(),KEY.encode()): raise HTTPException(401,'Invalid key')
@app.post('/explore')
def explore(job:ExploreJob,x_runner_key:str=Header(default='')):
    auth(x_runner_key)
    try: plan.check_public_url(job.url)
    except ValueError as e: raise HTTPException(400,str(e))
    if not lock.acquire(False): raise HTTPException(409,'Busy')
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            ctx=browser.new_context(service_workers='block')
            page=ctx.new_page(); page.set_default_timeout(8000)
            try: data=plan.explore(page,job.url,job.max_pages)
            except Exception as e: raise HTTPException(502,'Explore failed: '+type(e).__name__+' '+str(e)[:300])
            finally: browser.close()
        return data
    finally: lock.release()
def plan_attempt(browser,case,base_url,allow_submit,folder,n):
    log=[]; result={'attempt':n,'steps':log,'screenshot':None}
    ctx=browser.new_context(service_workers='block')
    try:
        page=ctx.new_page(); page.set_default_timeout(6000)
        try:
            plan.load(page,base_url)
            plan.run_steps(page,base_url,case.steps,log,allow_submit)
            result.update(status='PASS',actual='All steps passed')
        except plan.PlanError as exc:
            result.update(status='PLAN_ERROR',actual=str(exc)[:300])
        except AssertionError as exc:
            result.update(status='FAIL',actual=str(exc)[:300])
        except Exception as exc:
            result.update(status='ERROR',actual=type(exc).__name__+' '+str(exc)[:300])
        if result['status'] in ('FAIL','ERROR'):
            try:
                image=folder/f'{case.id}-{n}.png'
                page.screenshot(path=str(image),timeout=4000); result['screenshot']=image.name
            except Exception: result['capture_error']=True
        return result
    finally: ctx.close()
@app.post('/run-plan')
def run_plan(job:PlanJob,x_runner_key:str=Header(default='')):
    auth(x_runner_key)
    try: plan.check_public_url(job.base_url)
    except ValueError as e: raise HTTPException(400,str(e))
    if not lock.acquire(False): raise HTTPException(409,'Busy')
    try:
        t=time.monotonic(); folder=root/uuid.uuid4().hex; folder.mkdir(parents=True,exist_ok=True)
        rows=[]
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            for case in job.tests:
                attempts=[plan_attempt(browser,case,job.base_url,job.allow_submit,folder,1)]
                if attempts[0]['status'] in ('FAIL','ERROR'): attempts.append(plan_attempt(browser,case,job.base_url,job.allow_submit,folder,2))
                status=attempts[-1]['status']
                if len(attempts)>1 and status=='PASS': status='FLAKY'
                rows.append(dict(id=case.id,expected=case.title,status=status,attempts=attempts))
            browser.close()
        counts={s:sum(r['status']==s for r in rows) for s in ('PASS','FAIL','FLAKY','PLAN_ERROR','ERROR')}
        data=dict(run_id=folder.name,suite='plan',base_url=job.base_url,ok=counts['PASS']==len(rows),counts=counts,results=rows,seconds=round(time.monotonic()-t,2))
        (folder/'result.json').write_text(json.dumps(data,indent=2))
        return data
    finally: lock.release()