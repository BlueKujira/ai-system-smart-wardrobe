import base64
from copy import deepcopy
from uuid import uuid4
import pytest
import requests
from frontend.api_client import ApiClientError, request_prediction, request_outfit, upload_image
from conftest import Response

PAYLOAD={"item_id":"ITEM_001","image_path":"tests/test_image1.jpg"}

def test_success_headers_timeout_no_retries(monkeypatch,body):
    calls=[]
    def post(url,**kwargs):
        calls.append((url,kwargs))
        return Response(body=body)
    monkeypatch.setattr(requests,"post",post)
    r=request_prediction("http://test/","unit-secret",PAYLOAD)
    assert r.item_id=="ITEM_001"
    assert len(calls)==1
    assert calls[0][0]=="http://test/api/v1/predict"
    assert calls[0][1]["headers"]=={"Authorization":"Bearer unit-secret"}
    assert calls[0][1]["json"]==PAYLOAD
    assert calls[0][1]["timeout"]==(3,20)
    assert calls[0][1]["allow_redirects"] is False

@pytest.mark.parametrize("code",[401,403,413,422,429,503,500,302])
def test_statuses(monkeypatch,code):
    monkeypatch.setattr(requests,"post",lambda *a,**k:Response(code,headers={"Retry-After":"7"}))
    with pytest.raises(ApiClientError) as e: request_prediction("http://test","unit-secret",PAYLOAD)
    assert e.value.code==str(code)
    assert e.value.retry_after==("7" if code==429 else None)
    assert "unit-secret" not in str(e.value)

@pytest.mark.parametrize("error,code",[(requests.Timeout,"timeout"),(requests.ConnectionError,"connection"),(requests.RequestException,"network")])
def test_network_errors(monkeypatch,error,code):
    def fail(*a,**k): raise error("sensitive internal diagnostic")
    monkeypatch.setattr(requests,"post",fail)
    with pytest.raises(ApiClientError) as e: request_prediction("http://test","unit-secret",PAYLOAD)
    assert e.value.code==code and "sensitive" not in e.value.message

def test_no_token_no_network(monkeypatch):
    monkeypatch.setattr(requests,"post",lambda *a,**k:pytest.fail("Unexpected network call"))
    with pytest.raises(ApiClientError) as e: request_prediction("http://test","",PAYLOAD)
    assert e.value.code=="config"

@pytest.mark.parametrize("value",["not-a-url","ftp://example.com","http://user:password@example.com"])
def test_bad_url(value):
    with pytest.raises(ApiClientError): request_prediction(value,"unit-secret",PAYLOAD)

def test_json_decode_error(monkeypatch):
    monkeypatch.setattr(requests,"post",lambda *a,**k:Response(broken=True))
    with pytest.raises(ApiClientError) as e: request_prediction("http://test","unit-secret",PAYLOAD)
    assert e.value.code=="contract"

@pytest.mark.parametrize("kind",["missing","wrong-id","nan","inf","inconsistent","missing-labels"])
def test_invalid_response(monkeypatch,body,kind):
    if kind=="missing": body={}
    if kind=="wrong-id": body["item_id"]="OTHER"
    if kind=="nan": body["confidence"]=float("nan")
    if kind=="inf": body["confidence"]=float("inf")
    if kind=="inconsistent": body["degraded"]=True
    if kind=="missing-labels": body["attribute_labels"]={}
    monkeypatch.setattr(requests,"post",lambda *a,**k:Response(body=body))
    with pytest.raises(ApiClientError) as e: request_prediction("http://test","unit-secret",PAYLOAD)
    assert e.value.code=="contract"

def test_fallback_response(monkeypatch,body):
    body.update(source="fallback_rule",degraded=True,confidence=None,attributes=None,
                attribute_labels=None,needs_human_review=True,decision="manual_check")
    monkeypatch.setattr(requests,"post",lambda *a,**k:Response(body=body))
    result=request_prediction("http://test","unit-secret",PAYLOAD)
    assert result.confidence is None and result.degraded

def test_upload_json_and_contract(monkeypatch):
    image_id=uuid4()
    calls=[]
    def post(*a,**k):
        calls.append(k)
        return Response(body={"image_id":str(image_id),"image_path":"uploads/"+image_id.hex+".jpg"})
    monkeypatch.setattr(requests,"post",post)
    result=upload_image("http://test","unit-secret",b"image-bytes")
    assert result.image_id==image_id
    assert base64.b64decode(calls[0]["json"]["image_base64"])==b"image-bytes"

def outfit_body(ids):
    return dict(trace_id=str(uuid4()),outfit_id=str(uuid4()),source="rules",policy_version="1.0.0",
        item_ids=ids,complete=True,missing_categories=[],explanation="rule",warnings=[],
        timestamp_utc="2026-11-23T14:00:00Z")

@pytest.mark.parametrize("ids,excluded,available",[(["UNKNOWN"],[],True),(["A"],["A"],True),(["A"],[],False),(["A","A"],[],True),([],[],True)])
def test_outfit_membership(monkeypatch,ids,excluded,available):
    monkeypatch.setattr(requests,"post",lambda *a,**k:Response(body=outfit_body(ids)))
    with pytest.raises(ApiClientError):
        request_outfit("http://test","unit-secret",{"items":[{"item_id":"A","available":available}],"exclude_item_ids":excluded})
