"""Start official downloaded standalone Orthanc and plugins in a local research fixture."""
import argparse,json,os,secrets,subprocess,time
from pathlib import Path
from orthanc_bridge import Orthanc

def configuration(binary_dir,db,http_port,dicom_port,ai_port,password):
    plugins=[str((Path(binary_dir)/p).resolve()) for p in ("libOrthancDicomWeb.so","libOrthancOHIF.so")]
    return {
        "Name":"AtlasMedAI Dental research PACS","StorageDirectory":str(Path(db).resolve()),
        "IndexDirectory":str(Path(db).resolve()),"HttpPort":http_port,"RemoteAccessAllowed":False,
        "AuthenticationEnabled":True,"RegisteredUsers":{"atlas-test":password},
        "DicomAet":"TEST_PACS","DicomPort":dicom_port,"DicomCheckCalledAet":True,
        "DicomCheckModalityHost":True,"DicomAlwaysAllowStore":False,"DicomAlwaysAllowEcho":False,
        "DicomModalities":{"atlas":["ATLAS_AI","127.0.0.1",ai_port],"scanner":["TEST_SCANNER","127.0.0.1",11111]},
        "Plugins":plugins,"DicomWeb":{"Enable":True,"Root":"/dicom-web/","EnableWado":True,"WadoRoot":"/wado"},
        "OHIF":{"DataSource":"dicom-web"},"OverwriteInstances":False,
        "MaximumStorageSize":512,"MaximumPatientCount":10,
        "HttpsVerifyPeers":True,"ExecuteLuaEnabled":False,
    }
def start(binary_dir,runtime,http_port,dicom_port,ai_port,password):
    root=Path(runtime);root.mkdir(parents=True,exist_ok=True)
    cfg=root/"orthanc.json";cfg.write_text(json.dumps(configuration(binary_dir,root/"db",http_port,dicom_port,ai_port,password),indent=2));cfg.chmod(0o600)
    log=(root/"orthanc.log").open("w")
    proc=subprocess.Popen([str((Path(binary_dir)/"Orthanc").resolve()),str(cfg)],stdout=log,stderr=subprocess.STDOUT)
    log.close()
    client=Orthanc(f"http://127.0.0.1:{http_port}","atlas-test",password)
    for i in range(80):
        if proc.poll() is not None:raise RuntimeError((root/"orthanc.log").read_text()[-5000:])
        try:client.get("/system");return proc,client
        except Exception:time.sleep(.2)
    proc.terminate();proc.wait(timeout=5);raise RuntimeError("Orthanc startup timeout")
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary-dir",required=True);p.add_argument("--runtime",required=True)
    p.add_argument("--http-port",type=int,default=8042);p.add_argument("--dicom-port",type=int,default=11113);p.add_argument("--ai-port",type=int,default=11112)
    a=p.parse_args();pw=os.environ.get("ATLAS_ORTHANC_PASSWORD")
    if not pw:p.error("Set ATLAS_ORTHANC_PASSWORD")
    proc,client=start(a.binary_dir,a.runtime,a.http_port,a.dicom_port,a.ai_port,pw)
    try:print(client.base,flush=True);proc.wait()
    except KeyboardInterrupt:proc.terminate();proc.wait(timeout=5)
