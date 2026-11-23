"""Real HTTP checks through the same client used by Streamlit. Run with UI Python."""
import json
import os
from pathlib import Path
import sys

from frontend.api_client import ApiClientError, request_outfit, request_prediction, upload_image
from frontend.catalog import demo_items
from frontend.history import append_history, safe_csv, start_row
from frontend.images import prepare_image

ROOT=Path(__file__).resolve().parent.parent

def main():
    url=os.getenv('API_URL','http://127.0.0.1:8001')
    keys=json.loads((ROOT/'.local-secrets8.json').read_text(encoding='utf-8'))
    token=os.getenv('API_TOKEN') or os.getenv('APP_DEMO_TOKEN') or keys['predict']
    evidence=[]
    history=[]
    image=prepare_image((ROOT/'frontend/samples/test_image1.jpg').read_bytes())
    receipt=upload_image(url,token,image)
    evidence.append({'check':'real image uploaded','status':'passed','image_id':str(receipt.image_id)})
    payload={'item_id':'LIVE8_001','image_path':receipt.image_path}
    result=request_prediction(url,token,payload)
    assert result.source=='ml_model' and not result.degraded
    evidence.append({'check':'actual CNN via HTTP and validated client','status':'passed','body':result.model_dump(mode='json')})
    row=start_row('recognition',item_id=result.item_id,filename='test_image1.jpg')
    row.update(status='success',confidence=result.confidence,source=result.source,
               model_version=result.model_version,trace_id=str(result.trace_id))
    append_history(history,row)
    for credential,expected in [('intentionally-invalid','401'),(keys['readonly'],'403')]:
        try:
            request_prediction(url,credential,payload)
            raise AssertionError('Expected access error')
        except ApiClientError as exc:
            assert exc.code==expected
            evidence.append({'check':'HTTP '+expected,'status':'passed'})
            row=start_row('recognition',item_id=payload['item_id'],filename='test_image1.jpg')
            row.update(status='error',error_code=exc.code)
            append_history(history,row)
    try:
        request_prediction(url,token,{'item_id':'LIVE8_002','image_path':'tests/not-found.jpg'})
        raise AssertionError('Expected 422')
    except ApiClientError as exc:
        assert exc.code=='422'
        evidence.append({'check':'HTTP 422','status':'passed'})
    fields=('item_id','name','role','season','style','available','open_shoes')
    items=[{key:item[key] for key in fields} for item in demo_items()]
    body={'items':items,'temperature':12,'occasion':'casual','rain':False,'exclude_item_ids':[]}
    outfit=request_outfit(url,token,body)
    assert outfit.source=='rules' and outfit.complete and len(outfit.item_ids)==4
    evidence.append({'check':'rules outfit from manually entered sample wardrobe','status':'passed','body':outfit.model_dump(mode='json')})
    body['exclude_item_ids']=[i['item_id'] for i in items if i['role']=='shoes']
    incomplete=request_outfit(url,token,body)
    assert not incomplete.complete and 'shoes' in incomplete.missing_categories
    evidence.append({'check':'excluded shoes do not reappear; incomplete outfit','status':'passed'})
    exported=safe_csv(history)
    assert token.encode() not in exported and b'Authorization' not in exported and b'API_TOKEN' not in exported
    assert history[-1]['confidence'] is None
    evidence.append({'check':'CSV with real success and errors, no secrets or fake error score','status':'passed'})
    out=ROOT/'docs/evidence/lab8'
    out.mkdir(parents=True,exist_ok=True)
    (out/'live-client-results.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'live-client-history.csv').write_bytes(exported)
    print(str(len(evidence))+' real client/HTTP checks passed')

if __name__=='__main__':
    main()
