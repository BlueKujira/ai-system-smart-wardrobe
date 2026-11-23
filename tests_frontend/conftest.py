from copy import deepcopy
import pytest

BODY={
 "trace_id":"5c9d4220-f74d-4bd2-9540-1b6a8c1b9c74","item_id":"ITEM_001",
 "source":"ml_model","attributes":{"gender":2,"masterCategory":1,"subCategory":38,
 "articleType":103,"baseColour":44,"season":2,"usage":0,"weather":2},
 "attribute_labels":{"gender":"Men","masterCategory":"Apparel","subCategory":"Topwear",
 "articleType":"Shirts","baseColour":"White","season":"Summer","usage":"Casual","weather":"Sunny"},
 "confidence":0.87,"model_version":"test-only","needs_human_review":False,"decision":"classified",
 "threshold_used":0.5,"degraded":False,"timestamp_utc":"2026-11-23T14:00:00Z","latency_ms":12.4}

class Response:
    def __init__(self,status=200,body=None,headers=None,broken=False):
        self.status_code=status
        self.body=body
        self.headers=headers or {}
        self.broken=broken
    def json(self):
        if self.broken: raise ValueError("broken JSON")
        return self.body

@pytest.fixture
def body():
    return deepcopy(BODY)
