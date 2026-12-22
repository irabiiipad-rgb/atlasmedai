"""Local-only Orthanc bridge for explicit completed synthetic acquisition."""
import argparse, base64, json, os, re
from urllib.request import Request,build_opener,ProxyHandler,HTTPRedirectHandler
from urllib.parse import urlsplit,quote
from pathlib import Path
from dental import DEMO_ID,valid_uid
from orchestrator import Orchestrator,SOP_2D
from pydicom.uid import CTImageStorage

ORT_ID=re.compile(r"^[0-9a-f]{8}(?:-[0-9a-f]{8}){4}$")
def ort_id(value):
    if not isinstance(value,str) or not ORT_ID.fullmatch(value):raise ValueError("Invalid Orthanc resource ID")
    return value

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError("Unexpected redirect from local Orthanc")
class Orthanc:
    def __init__(self,url,user,password):
        u=urlsplit(url)
        if u.scheme!="http" or u.hostname!="127.0.0.1" or not u.port or u.username or u.password or u.path not in ("","/") or u.query or u.fragment:
            raise ValueError("Local test Orthanc URL only")
        self.base=f"http://127.0.0.1:{u.port}"
        self.auth="Basic "+base64.b64encode(f"{user}:{password}".encode()).decode()
        self.opener=build_opener(ProxyHandler({}),NoRedirect())
    def raw(self,path,body=None,accept="application/json"):
        if not path.startswith("/") or path.startswith("//"):raise ValueError("Invalid relative endpoint")
        data=None if body is None else json.dumps(body).encode()
        req=Request(self.base+path,data=data,headers={"Authorization":self.auth,"Content-Type":"application/json","Accept":accept})
        with self.opener.open(req,timeout=90) as res:return res.read(),res.headers
    def get(self,path,body=None):
        return json.loads(self.raw(path,body)[0])
    def series_inputs(self,sid,view=None):
        s=self.get("/series/"+ort_id(sid))
        ids=[ort_id(i) for i in s["Instances"]]
        if not ids or len(ids)>10000:raise ValueError("Invalid series size")
        tags=[self.get("/instances/"+i+"/simplified-tags") for i in ids]
        study={valid_uid(t["StudyInstanceUID"]) for t in tags}
        series={valid_uid(t["SeriesInstanceUID"]) for t in tags}
        if len(study)!=1 or len(series)!=1:raise ValueError("Mixed study/series")
        uids=[valid_uid(t["SOPInstanceUID"]) for t in tags]
        if len(set(uids))!=len(uids):raise ValueError("Duplicate SOP UIDs")
        for t in tags:
            if t.get("PatientID")!=DEMO_ID or "DERIVED" in t.get("ImageType","").split("\\") or int(t.get("NumberOfFrames",1))!=1:
                raise ValueError("Only original synthetic single-frame acquisitions")
        sops={t["SOPClassUID"] for t in tags};mods={t.get("Modality") for t in tags}
        if sops=={str(CTImageStorage)} and mods=={"CT"} and view is None and len(ids)>=2:pass
        elif len(ids)==1 and len(sops)==1 and sops<=SOP_2D and mods<= {"DX","IO"} and view in ("bitewing","periapical"):pass
        else:raise ValueError("Unsupported acquisition or missing intraoral view")
        return ids,next(iter(study)),next(iter(series)),uids
    def submit(self,o,sid,view=None):
        # The operator/gateway MUST declare the acquisition completed before invoking.
        ids,study,series,uids=self.series_inputs(sid,view)
        j=o.register(study,series,uids,view)
        r=o.get(j)
        if r["state"]=="waiting":
            # Send immutable instance list, never the whole study (prevents derived-loop).
            response=self.get("/modalities/atlas/store",{"Resources":ids,"Synchronous":True})
        else:response={"already_registered":True,"state":r["state"]}
        return {"job":j,"source_count":len(ids),"study_uid":study,"series_uid":series,"orthanc_transfer":response}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url",default="http://127.0.0.1:8042");p.add_argument("--user",default="atlas-test")
    p.add_argument("--root",required=True);p.add_argument("--series",required=True)
    p.add_argument("--view",choices=["bitewing","periapical"]);p.add_argument("--confirm-complete",action="store_true",required=True)
    a=p.parse_args();password=os.environ.get("ATLAS_ORTHANC_PASSWORD")
    if not password:p.error("Set ATLAS_ORTHANC_PASSWORD in the environment")
    print(json.dumps(Orthanc(a.url,a.user,password).submit(Orchestrator(a.root),a.series,a.view),indent=2))
if __name__=="__main__":main()
