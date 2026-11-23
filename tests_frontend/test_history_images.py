from io import BytesIO
import csv
import pytest
from PIL import Image
from frontend.api_client import ApiClientError
from frontend.history import append_history, safe_csv
from frontend.images import prepare_image

def test_history_bound_and_secret_whitelist():
    rows=[]
    for i in range(110):
        append_history(rows,{"item_id":str(i),"Authorization":"secret","API_TOKEN":"secret"})
    assert len(rows)==100 and rows[0]["item_id"]=="10"
    exported=safe_csv(rows).decode("utf-8-sig")
    assert "secret" not in exported and "Authorization" not in exported and "API_TOKEN" not in exported

@pytest.mark.parametrize("filename",["=SUM(A1:A2)","+danger","-danger","@danger","  =1+1"])
def test_csv_formula_protection(filename):
    text=safe_csv([{"filename":filename,"temperature":-5}]).decode("utf-8-sig")
    row=next(csv.DictReader(text.splitlines()))
    assert row["filename"]=="'"+filename
    assert row["temperature"]=="-5"

def test_preprocess_real_image():
    image=Image.new("RGB",(1600,1200),"blue")
    data=BytesIO()
    image.save(data,"PNG")
    result=prepare_image(data.getvalue())
    with Image.open(BytesIO(result)) as img:
        assert img.format=="JPEG" and max(img.size)<=1280
    assert len(result)<=1024*1024

@pytest.mark.parametrize("data",[b"",b"not-an-image",b"x"*(5*1024*1024+1)],ids=["empty","invalid","too-large"])
def test_bad_images(data):
    with pytest.raises(ApiClientError): prepare_image(data)
