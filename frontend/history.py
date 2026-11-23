import csv
from io import StringIO
from datetime import datetime, timezone

COLUMNS = ["requested_at","action","item_id","filename","temperature","occasion","rain",
           "status","confidence","decision","source","model_version","trace_id","server_ms","client_ms","error_code"]
MAX_HISTORY = 100

def start_row(action, **inputs):
    return {"requested_at":datetime.now(timezone.utc).isoformat(),"action":action,**inputs}

def append_history(history, row):
    history.append({k:row.get(k) for k in COLUMNS})
    del history[:-MAX_HISTORY]

def safe_csv(rows):
    def safe(value):
        if isinstance(value,str) and value.lstrip().startswith(("=","+","-","@","\t","\r","\n")):
            return "'" + value
        return value
    out=StringIO(newline="")
    writer=csv.DictWriter(out,fieldnames=COLUMNS)
    writer.writeheader()
    for row in rows:
        writer.writerow({key:safe(row.get(key)) for key in COLUMNS})
    return out.getvalue().encode("utf-8-sig")
