"""Live Oracle to memory-only S3 to isolated Lambda ZIP to production React."""
import json
import os
import subprocess
import sys
from decimal import Decimal

from cloud.contract import FIELDS
from pipeline.publish_dashboard import publish
from scripts.build_lambda import ARTIFACT, ROOT, build
from tests.live_qa import get
from tests.test_cloud import MemoryStore

# No site packages, credentials, Oracle or network needed by this child process.
ISOLATED = """
import contextlib,io,json,sys,time
sys.path.insert(0,sys.argv[1])
from cloud import handler
objects=json.load(sys.stdin)
class Store:
    def get_object(self,Bucket,Key):
        return {'Body':io.BytesIO(objects[Key].encode())}
handler._s3=Store()
responses={}
with contextlib.redirect_stdout(io.StringIO()):
    for name in ['health',*handler.FIELDS,'products/top?limit=100','products/top?limit=1']:
        path,_,query=name.partition('?')
        event={'rawPath':'/api/'+path,'rawQueryString':query,'requestContext':{'http':{'method':'GET'}}}
        result=handler.lambda_handler(event,None)
        assert result['statusCode']==200, name
        responses[name]=json.loads(result['body'])
assert 'oracledb' not in sys.modules and 'config.database' not in sys.modules
print(json.dumps(responses))
"""


def main():
    print("Archive", build(),flush=True)
    store=MemoryStore()
    publish(store, "private")
    encoded=json.dumps({k:v[0].decode() for k,v in store.objects.items()})
    clean_env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","TEMP","TMP","PATH")}
    clean_env["RETAILX_S3_BUCKET"]="private"
    child=subprocess.run([sys.executable,"-I","-S","-c",ISOLATED,str(ARTIFACT)],
                         text=True,input=encoded,capture_output=True,env=clean_env,check=True)
    results=json.loads(child.stdout,parse_float=Decimal)
    for name in ["health",*FIELDS,"products/top?limit=100","products/top?limit=1"]:
        data=get(name)
        cloud=results[name]
        if name=="health":
            assert set(data)<=set(cloud) and cloud["database"]=="S3"
            assert cloud["database_connected"] and not cloud["stale"]
        else:
            assert cloud==data,name
        print(name,"passed",flush=True)
    # Playwright needs Windows installation paths to locate the Chrome executable.
    browser_env = {k:v for k,v in os.environ.items() if not k.startswith(("ORACLE_", "AWS_"))}
    subprocess.run(["node","tests/cloud.mjs"],input=child.stdout,text=True,
                   check=True,cwd=ROOT/"frontend",env=browser_env)


if __name__=="__main__":
    main()
