import sys,urllib.request as u, json,os
suite=sys.argv[1] if len(sys.argv)>1 else 'smoke'
req=u.Request('http://localhost:3000/run',json.dumps({'suite':suite}).encode(),
              {'Content-Type':'application/json','X-Runner-Key':os.environ['RUNNER_KEY']})
with u.urlopen(req,timeout=900) as r: print(json.dumps(json.load(r),indent=2))
