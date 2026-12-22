"""Persistent local synthetic-only research job orchestration."""
import argparse, hashlib, json, os, shutil, sqlite3, time, uuid
from datetime import datetime, timezone
from pathlib import Path
from contextlib import contextmanager
import pydicom
from pydicom.uid import CTImageStorage,DigitalXRayImageStorageForPresentation,DigitalIntraOralXRayImageStorageForPresentation
from dental import valid_uid,DEMO_ID,send,start_receiver

STATES=("waiting","processing","ready","sending","delivered","failed","return_failed")
SOP_2D={str(DigitalXRayImageStorageForPresentation),str(DigitalIntraOralXRayImageStorageForPresentation)}
def now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

class Orchestrator:
    def __init__(self, root, config=None):
        self.root=Path(root).resolve();self.root.mkdir(parents=True,exist_ok=True)
        self.inbox=self.root/"inbox";self.inbox.mkdir(exist_ok=True)
        self.jobs=self.root/"jobs";self.jobs.mkdir(exist_ok=True)
        self.db=self.root/"queue.sqlite3"
        self.config=config or {}
        with self.conn() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript("""
            CREATE TABLE IF NOT EXISTS jobs(
                id TEXT PRIMARY KEY, study TEXT NOT NULL, series TEXT NOT NULL,
                uids TEXT NOT NULL, view TEXT, state TEXT NOT NULL, route TEXT,
                created TEXT NOT NULL, updated TEXT NOT NULL, error TEXT,
                attempts INTEGER DEFAULT 0, returns INTEGER DEFAULT 0,
                outputs TEXT, elapsed REAL, UNIQUE(study,series));
            CREATE TABLE IF NOT EXISTS events(
                seq INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT, ts TEXT, state TEXT, msg TEXT);
            """)
    @contextmanager
    def conn(self):
        c=sqlite3.connect(self.db,timeout=10);c.row_factory=sqlite3.Row
        try:
            yield c;c.commit()
        except BaseException:
            c.rollback();raise
        finally:c.close()
    def log(self,c,j,state,msg):
        c.execute("INSERT INTO events(job,ts,state,msg) VALUES(?,?,?,?)",(j,now(),state,msg))
    def get(self,j):
        with self.conn() as c:
            r=c.execute("SELECT * FROM jobs WHERE id=?",(j,)).fetchone()
            if not r:raise ValueError("Unknown job")
            return dict(r)
    def list(self):
        with self.conn() as c:return [dict(r) for r in c.execute("SELECT * FROM jobs ORDER BY created DESC,id")]
    def events(self):
        with self.conn() as c:return [dict(r) for r in c.execute("SELECT * FROM events ORDER BY seq DESC LIMIT 100")]
    def register(self,study,series,uids,view=None):
        study,series=valid_uid(study),valid_uid(series)
        if not isinstance(uids,(list,tuple)):raise ValueError("SOP UID list required")
        uids=sorted(valid_uid(x) for x in uids)
        if not uids or len(uids)>10000 or len(set(uids))!=len(uids):raise ValueError("Expected unique, explicit source SOP UIDs")
        if view not in (None,"bitewing","periapical"):raise ValueError("Unsupported view")
        uids=json.dumps(uids)
        with self.conn() as c:
            c.execute("BEGIN IMMEDIATE")
            r=c.execute("SELECT * FROM jobs WHERE study=? AND series=?",(study,series)).fetchone()
            if r:
                if r["uids"]!=uids or r["view"]!=view:raise ValueError("Conflicting manifest for registered series")
                return r["id"]
            j=uuid.uuid4().hex
            c.execute("INSERT INTO jobs(id,study,series,uids,view,state,created,updated) VALUES(?,?,?,?,?,?,?,?)",
                      (j,study,series,uids,view,"waiting",now(),now()))
            self.log(c,j,"waiting","Explicit source manifest registered")
            return j
    def guard(self,d):
        with self.conn() as c:
            r=c.execute("SELECT uids FROM jobs WHERE study=? AND series=?",(str(d.StudyInstanceUID),str(d.SeriesInstanceUID))).fetchone()
        return not r or str(d.SOPInstanceUID) in json.loads(r["uids"])
    def transition(self,j,old,new,msg,**fields):
        allowed={"route","error","outputs","elapsed","attempts","returns"}
        if not set(fields)<=allowed:raise ValueError("Invalid fields")
        updates={"state":new,"updated":now(),**fields}
        sql=", ".join(k+"=?" for k in updates)
        with self.conn() as c:
            n=c.execute("UPDATE jobs SET "+sql+" WHERE id=? AND state=?",(*updates.values(),j,old)).rowcount
            if n:self.log(c,j,new,msg)
            return bool(n)
    def recover(self):
        # Call once while holding the single-worker OS lock.
        for r in self.list():
            if r["state"]=="processing":
                self.transition(r["id"],"processing","failed","Worker interrupted; explicit retry required",error="Interrupted inference")
            elif r["state"]=="sending":
                self.transition(r["id"],"sending","return_failed","Delivery interrupted; retry same UIDs",error="Interrupted delivery")
    def retry(self,j):
        r=self.get(j)
        if r["state"]=="return_failed":target="ready"
        elif r["state"]=="failed":target="waiting"
        else:raise ValueError("Only failed jobs can be retried")
        if not self.transition(j,r["state"],target,"Operator requested retry",error=None):raise ValueError("Concurrent change")
    def acquire(self,r):
        src=self.inbox/r["study"]/r["series"];expected=set(json.loads(r["uids"]))
        observed={p.stem for p in src.glob("*.dcm")}
        if observed-expected:
            self.transition(r["id"],"waiting","failed","Unexpected source instance",error="Source UID set differs from manifest")
            return None
        if observed!=expected:return None
        if not self.transition(r["id"],"waiting","processing","Complete manifest received",attempts=r["attempts"]+1,error=None):return None
        return src
    def process(self,r,src):
        j=r["id"];base=self.jobs/j;started=time.monotonic()
        # An inference retry is never allowed after output publication.
        if base.exists():shutil.rmtree(base)
        base.mkdir();snapshot=base/"source";snapshot.mkdir()
        expected=json.loads(r["uids"])
        for uid in expected:
            p=src/(uid+".dcm");shutil.copyfile(p,snapshot/p.name)
        ds=[pydicom.dcmread(p) for p in snapshot.glob("*.dcm")]
        if {str(d.SOPInstanceUID) for d in ds}!=set(expected):raise ValueError("Snapshot UID mismatch")
        if any(str(d.StudyInstanceUID)!=r["study"] or str(d.SeriesInstanceUID)!=r["series"] or d.PatientID!=DEMO_ID or "DERIVED" in d.get("ImageType",[]) for d in ds):
            raise ValueError("Source identity mismatch")
        sops={str(d.SOPClassUID) for d in ds}
        if sops=={str(CTImageStorage)} and all(d.Modality=="CT" for d in ds) and not r["view"]:
            route="CT → "+("geometric demo (not AI)" if self.config.get("ct_demo") else (" + ".join(name for key,name in (("dental_model","DentalSegmentator"),("toothseg_weights","ToothSeg")) if self.config.get(key)) or "unconfigured"))
            self.transition_route(j,route)
            import pipeline
            masks=[]
            if self.config.get("ct_demo"):
                if self.config.get("dental_model") or self.config.get("toothseg_weights"):raise ValueError("Demo and real models cannot mix")
            else:
                if not self.config.get("dental_model") and not self.config.get("toothseg_weights"):raise ValueError("No CT model configured")
                if self.config.get("toothseg_weights"):
                    from toothseg_adapter import run as toothrun
                    mask=toothrun(snapshot,len(ds),self.config["toothseg_weights"],self.config["toothseg_repo"],base/"toothseg",self.config.get("device","cpu"))
                    masks.append(("ToothSeg",mask))
            paths=pipeline.run(snapshot,base/"output",len(ds),model=self.config.get("dental_model"),external_masks=masks,device=self.config.get("device","cpu"),demo=bool(self.config.get("ct_demo")))
        elif len(ds)==1 and len(sops)==1 and sops<=SOP_2D and r["view"] in ("bitewing","periapical"):
            route="2D "+r["view"]+" → Caries AI";self.transition_route(j,route)
            if not self.config.get("caries_weights"):raise ValueError("Caries model not configured")
            from caries import run
            paths=run(next(snapshot.glob("*.dcm")),r["view"],self.config["caries_weights"],base/"output",device=self.config.get("device","cpu"))
        else:raise ValueError("Unsupported acquisition or missing explicit intraoral view")
        if not paths:raise ValueError("No output objects")
        outputs=[]
        source_sops=set(expected)
        for p in paths:
            p=Path(p);d=pydicom.dcmread(p)
            if str(d.StudyInstanceUID)!=r["study"] or d.PatientID!=DEMO_ID or str(d.SOPInstanceUID) in source_sops:raise ValueError("Output identity mismatch")
            outputs.append({"path":str(p.relative_to(base)),"uid":str(d.SOPInstanceUID),"sha256":digest(p)})
        if len({o["uid"] for o in outputs})!=len(outputs):raise ValueError("Duplicate output UID")
        self.transition(j,"processing","ready","Outputs persisted and hashed",outputs=json.dumps(outputs),elapsed=round(time.monotonic()-started,3))
    def transition_route(self,j,route):
        with self.conn() as c:c.execute("UPDATE jobs SET route=?,updated=? WHERE id=? AND state='processing'",(route,now(),j))
    def deliver(self,r):
        j=r["id"]
        if not self.transition(j,"ready","sending","Starting C-STORE return",returns=r["returns"]+1,error=None):return
        try:
            files=[]
            for o in json.loads(r["outputs"]):
                p=self.jobs/j/o["path"]
                if digest(p)!=o["sha256"]:raise ValueError("Published output integrity mismatch")
                files.append(p)
            send(files,int(self.config["pacs_port"]),self.config.get("pacs_aet","TEST_PACS"),"ATLAS_AI")
            self.transition(j,"sending","delivered","All C-STORE statuses successful")
        except Exception as e:
            self.transition(j,"sending","return_failed","Delivery failed; retain output UIDs",error=str(e)[:500])
    def tick(self):
        # Bounded automatic resend is opt-in; no silent recomputation.
        delay=self.config.get("auto_retry_seconds")
        limit=int(self.config.get("max_return_attempts",3))
        if delay is not None and float(delay)>=1 and limit>1:
            for r in self.list():
                age=(datetime.now(timezone.utc)-datetime.fromisoformat(r["updated"])).total_seconds()
                if r["state"]=="return_failed" and r["returns"]<limit and age>=float(delay):
                    self.transition(r["id"],"return_failed","ready","Scheduled retry of same published objects",error=None)
        for r in self.list():
            if r["state"]=="waiting":
                src=self.acquire(r)
                if src is not None:
                    try:self.process(r,src)
                    except Exception as e:self.transition(r["id"],"processing","failed","Processing failed",error=str(e)[:500])
        for r in self.list():
            if r["state"]=="ready":self.deliver(r)
    def worker(self,interval=.5):
        # Linux local single-worker lock; CLI registration may run concurrently.
        import fcntl
        with open(self.root/"worker.lock","a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.recover()
            while True:self.tick();time.sleep(interval)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",required=True);p.add_argument("--config")
    sub=p.add_subparsers(dest="action",required=True)
    s=sub.add_parser("register");s.add_argument("manifest")
    s=sub.add_parser("register-folder");s.add_argument("folder");s.add_argument("--view",choices=["bitewing","periapical"])
    s=sub.add_parser("retry");s.add_argument("id")
    sub.add_parser("status");sub.add_parser("worker");sub.add_parser("serve")
    a=p.parse_args()
    cfg=json.loads(Path(a.config).read_text()) if a.config else {}
    o=Orchestrator(a.root,cfg)
    if a.action=="register":
        m=json.loads(Path(a.manifest).read_text());print(o.register(m["study_uid"],m["series_uid"],m["sop_uids"],m.get("view")))
    elif a.action=="register-folder":
        files=sorted(Path(a.folder).glob("*.dcm"))
        if not files:raise ValueError("No DICOM files in declared completed source folder")
        ds=[pydicom.dcmread(f,stop_before_pixels=True) for f in files]
        if len({(str(d.StudyInstanceUID),str(d.SeriesInstanceUID)) for d in ds})!=1 or any(d.PatientID!=DEMO_ID for d in ds):
            raise ValueError("Expected one synthetic series")
        print(o.register(str(ds[0].StudyInstanceUID),str(ds[0].SeriesInstanceUID),[str(d.SOPInstanceUID) for d in ds],a.view))
    elif a.action=="retry":o.retry(a.id)
    elif a.action=="status":print(json.dumps(o.list(),indent=2))
    elif a.action=="worker":o.worker()
    else:
        from dashboard import start_dashboard
        d=start_dashboard(o,int(cfg.get("dashboard_port",8080)))
        receiver=start_receiver(o.inbox,int(cfg.get("receive_port",11112)),"ATLAS_AI",cfg.get("source_aet","TEST_SCANNER"),False,source_only=True,guard=o.guard)
        try:o.worker()
        finally:receiver.shutdown();d.shutdown();d.server_close()
if __name__=="__main__":main()
