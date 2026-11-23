import base64
from pathlib import Path
import pytest
from app.config import PROJECT_ROOT
from conftest import HEADERS

def test_upload_saved_inside_server_directory(client_factory,tmp_path):
    c=client_factory(project_root=tmp_path)
    raw=(PROJECT_ROOT/"tests/test_image1.jpg").read_bytes()
    r=c.post("/api/v1/images",json={"image_base64":base64.b64encode(raw).decode()},headers=HEADERS)
    assert r.status_code==200
    data=r.json()
    assert data["image_path"].startswith("uploads/")
    assert (tmp_path/data["image_path"]).is_file()

@pytest.mark.parametrize("data",["???=","bm90YW5pbWFnZQ=="])
def test_bad_upload(client,data):
    assert client.post("/api/v1/images",json={"image_base64":data},headers=HEADERS).status_code==422

def test_upload_requires_auth(client):
    assert client.post("/api/v1/images",json={"image_base64":"YQ=="}).status_code==401

def items():
    return [
      dict(item_id="TOP",name="Рубашка",role="top",season="all"),
      dict(item_id="BOTTOM",name="Джинсы",role="bottom",season="all"),
      dict(item_id="SHOES",name="Кроссовки",role="shoes",season="all"),
      dict(item_id="COAT",name="Пальто",role="outer",season="demi")]

def outfit(client,**updates):
    payload=dict(items=items(),temperature=12,occasion="casual",rain=False)
    payload.update(updates)
    return client.post("/api/v1/outfits",json=payload,headers=HEADERS)

def test_complete_outfit(client):
    r=outfit(client)
    assert r.status_code==200
    b=r.json()
    assert b["complete"] and set(b["item_ids"])=={"TOP","BOTTOM","SHOES","COAT"}
    assert b["source"]=="rules" and b["trace_id"]==r.headers["X-Trace-ID"]

def test_excluded_item_produces_incomplete_result(client):
    b=outfit(client,exclude_item_ids=["SHOES"]).json()
    assert "SHOES" not in b["item_ids"]
    assert not b["complete"] and b["missing_categories"]==["shoes"]

def test_unavailable_item_not_used(client):
    wardrobe=items()
    wardrobe[0]["available"]=False
    b=outfit(client,items=wardrobe).json()
    assert "TOP" not in b["item_ids"] and not b["complete"]

def test_empty_wardrobe_no_fake_outfit(client):
    b=outfit(client,items=[]).json()
    assert b["item_ids"]==[] and not b["complete"]

def test_rain_excludes_open_shoes(client):
    wardrobe=items()
    wardrobe[2]["open_shoes"]=True
    b=outfit(client,items=wardrobe,rain=True).json()
    assert "SHOES" not in b["item_ids"] and b["warnings"]

def test_hot_weather_excludes_winter_items(client):
    wardrobe=items()
    wardrobe[0]["season"]="winter"
    b=outfit(client,items=wardrobe,temperature=30).json()
    assert "TOP" not in b["item_ids"] and "COAT" not in b["item_ids"]

def test_dress_can_replace_top_and_bottom(client):
    b=outfit(client,items=[dict(item_id="DRESS",name="Платье",role="dress",season="all"),
                           dict(item_id="SHOES",name="Туфли",role="shoes",season="all")],temperature=20).json()
    assert b["complete"] and set(b["item_ids"])=={"DRESS","SHOES"}

@pytest.mark.parametrize("updates",[{"temperature":51},{"occasion":"unknown"},{"items":items()+items()[:1]}])
def test_invalid_outfit_input(client,updates):
    assert outfit(client,**updates).status_code==422

def test_root_redirects_to_docs(client):
    assert client.get("/",follow_redirects=False).headers["location"]=="/docs"
