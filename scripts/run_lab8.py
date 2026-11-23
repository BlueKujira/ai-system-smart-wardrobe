"""Start independent API + UI processes and stop both on Ctrl+C."""
import argparse
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

ROOT=Path(__file__).resolve().parent.parent

def free_port(preferred):
    for port in range(preferred,preferred+30):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1",port))
                return port
            except OSError:
                pass
    raise RuntimeError("No free local port")

def wait_for(url,process,seconds=120):
    for _ in range(seconds*2):
        if process.poll() is not None:
            raise RuntimeError("A component stopped. See .runtime logs.")
        try:
            with urllib.request.urlopen(url,timeout=2) as response:
                if response.status==200:
                    return
        except (urllib.error.URLError,TimeoutError):
            time.sleep(.5)
    raise RuntimeError("Component startup timed out. See .runtime logs.")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--backend-python",required=True)
    p.add_argument("--ui-python",required=True)
    p.add_argument("--api-port",type=int,default=8001)
    p.add_argument("--ui-port",type=int,default=8501)
    p.add_argument("--no-browser",action="store_true")
    args=p.parse_args()
    api_port,ui_port=free_port(args.api_port),free_port(args.ui_port)
    api_url="http://127.0.0.1:"+str(api_port)
    ui_url="http://127.0.0.1:"+str(ui_port)
    credentials=ROOT/".local-secrets8.json"
    if credentials.exists():
        keys=json.loads(credentials.read_text(encoding="utf-8"))
    else:
        keys={"predict":secrets.token_urlsafe(32),"readonly":secrets.token_urlsafe(32)}
        credentials.write_text(json.dumps(keys),encoding="utf-8")
    token=os.getenv("APP_DEMO_TOKEN") or keys["predict"]
    backend_env=dict(os.environ,APP_DEMO_TOKEN=token,APP_READONLY_TOKEN=keys["readonly"],
                     PYTHONIOENCODING="utf-8",TF_CPP_MIN_LOG_LEVEL="2")
    ui_env=dict(os.environ,API_URL=api_url,API_TOKEN=token,PYTHONIOENCODING="utf-8")
    runtime=ROOT/".runtime"
    runtime.mkdir(exist_ok=True)
    logs=[(runtime/name).open("w",encoding="utf-8") for name in ("backend.log","frontend.log")]
    processes=[]
    flags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0
    try:
        backend=subprocess.Popen([args.backend_python,"-m","uvicorn","app.main:app",
            "--host","127.0.0.1","--port",str(api_port),"--workers","1"],cwd=ROOT,
            env=backend_env,stdout=logs[0],stderr=logs[0],creationflags=flags)
        processes.append(backend)
        print("Starting the real model...",flush=True)
        wait_for(api_url+"/health",backend)
        frontend=subprocess.Popen([args.ui_python,"-m","streamlit","run","frontend/app.py",
            "--server.port",str(ui_port),"--server.address","127.0.0.1","--server.headless","true",
            "--browser.gatherUsageStats","false"],cwd=ROOT,env=ui_env,
            stdout=logs[1],stderr=logs[1],creationflags=flags)
        processes.append(frontend)
        wait_for(ui_url+"/_stcore/health",frontend)
        (runtime/"addresses.json").write_text(json.dumps({"frontend":ui_url,"api":api_url}),encoding="utf-8")
        print("OPEN: "+ui_url,flush=True)
        print("API docs: "+api_url+"/docs",flush=True)
        print("Keep this window open. Stop both programs with Ctrl+C.",flush=True)
        if not args.no_browser:
            webbrowser.open(ui_url)
        while all(process.poll() is None for process in processes):
            time.sleep(.5)
        raise RuntimeError("A component stopped. See .runtime logs.")
    except KeyboardInterrupt:
        print("Stopping...",flush=True)
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
        for log in logs:
            log.close()

if __name__=="__main__":
    main()
