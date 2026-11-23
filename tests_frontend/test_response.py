from copy import deepcopy
from uuid import uuid4
import pytest
from pydantic import ValidationError
from frontend.response_validation import ApiResponse, UploadResponse

def test_valid(body):
    assert ApiResponse.model_validate(body).source=="ml_model"

@pytest.mark.parametrize("value",[-0.1,1.1,float("nan"),float("inf")])
def test_finite_score(body,value):
    body["confidence"]=value
    with pytest.raises(ValidationError): ApiResponse.model_validate(body)

@pytest.mark.parametrize("change",[
    {"trace_id":"not-uuid"},{"model_version":""},{"latency_ms":-1},
    {"timestamp_utc":"2026-11-23T14:00:00"},{"confidence":0.2},
    {"source":"unknown"},{"confidence":None},{"decision":"manual_check"},
])
def test_invalid_metadata_or_consistency(body,change):
    body.update(change)
    with pytest.raises(ValidationError): ApiResponse.model_validate(body)

def test_fallback_must_not_have_score(body):
    body.update(source="fallback_rule",degraded=True,confidence=0.5,attributes=None,
                attribute_labels=None,needs_human_review=True,decision="manual_check")
    with pytest.raises(ValidationError): ApiResponse.model_validate(body)

def test_upload_must_not_reference_arbitrary_file():
    image_id=uuid4()
    for path in ["../private.jpg","tests/test_image1.jpg","uploads/"+uuid4().hex+".jpg"]:
        with pytest.raises(ValidationError):
            UploadResponse(image_id=image_id,image_path=path)
