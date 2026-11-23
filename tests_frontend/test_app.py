from copy import deepcopy
from pathlib import Path
import requests
from streamlit.testing.v1 import AppTest
from conftest import BODY, Response

APP=Path(__file__).resolve().parent.parent/'frontend/app.py'

def control(elements,label):
    return next(e for e in elements if e.label==label)

def fixture_app(monkeypatch,mode='success'):
    monkeypatch.setenv('API_TOKEN','unit-test-only')
    monkeypatch.setenv('API_URL','http://test')
    monkeypatch.setattr(requests,'get',lambda *a,**k:Response(body={'model_loaded':True}))
    def post(url,**kwargs):
        from uuid import uuid4
        if url.endswith('/images'):
            image_id=uuid4()
            return Response(body={'image_id':str(image_id),'image_path':'uploads/'+image_id.hex+'.jpg'})
        if url.endswith('/outfits'):
            return Response(body=dict(trace_id=str(uuid4()),outfit_id=str(uuid4()),source='rules',policy_version='test-only',
                item_ids=['demo_shirt','demo_jeans','demo_sneakers','demo_coat'],complete=True,missing_categories=[],
                explanation='Explicit test rule response',warnings=[],timestamp_utc='2026-11-23T14:00:00Z'))
        body=deepcopy(BODY)
        body['item_id']=kwargs['json']['item_id']
        if mode=='fallback':
            body.update(source='fallback_rule',degraded=True,confidence=None,attributes=None,
                        attribute_labels=None,decision='manual_check',needs_human_review=True)
        return Response(body=body)
    monkeypatch.setattr(requests,'post',post)
    return AppTest.from_file(str(APP),default_timeout=15).run()

def select_sample(at):
    control(at.radio,'Источник фото').set_value('Пример из проекта').run()

def test_success_and_save_actual_ui_flow(monkeypatch):
    at=fixture_app(monkeypatch)
    assert not at.exception
    select_sample(at)
    control(at.button,'Распознать вещь').click().run()
    assert not at.exception
    assert at.metric[0].value=='0,870'
    control(at.button,'Сохранить в гардероб').click().run()
    assert len(at.session_state['wardrobe'])==1
    assert at.session_state['history'][-1]['status']=='success'
    control(at.radio,'Разделы').set_value('История').run()
    assert not at.exception
    assert any('Время UTC' in m.value for m in at.markdown)

def test_fallback_has_no_score_and_cannot_save(monkeypatch):
    at=fixture_app(monkeypatch,mode='fallback')
    select_sample(at)
    control(at.button,'Распознать вещь').click().run()
    assert not at.exception and len(at.metric)==0
    assert any('Резервный режим' in w.value for w in at.warning)
    assert not any(b.label=='Сохранить в гардероб' for b in at.button)
    assert at.session_state['history'][-1]['confidence'] is None

def test_failure_clears_previous_success(monkeypatch):
    at=fixture_app(monkeypatch)
    select_sample(at)
    control(at.button,'Распознать вещь').click().run()
    assert len(at.metric)==1
    monkeypatch.setattr(requests,'post',lambda *a,**k:Response(status=401))
    control(at.button,'Распознать вещь').click().run()
    assert not at.exception and len(at.metric)==0
    assert at.session_state['latest_result'] is None
    assert at.session_state['history'][-1]['status']=='error'
    assert at.session_state['history'][-1]['confidence'] is None

def test_new_photo_clears_result_and_changes_item_id(monkeypatch):
    at=fixture_app(monkeypatch)
    select_sample(at)
    control(at.button,'Распознать вещь').click().run()
    old=at.session_state['latest_result'].item_id
    control(at.selectbox,'Пример').set_value('test_image2.jpg').run()
    assert at.session_state['latest_result'] is None
    assert at.session_state['new_item_id']!=old
    assert not at.exception

def test_manual_wardrobe_is_explicit(monkeypatch):
    at=fixture_app(monkeypatch)
    control(at.radio,'Разделы').set_value('Мой гардероб').run()
    control(at.button,'Добавить учебный набор').click().run()
    assert not at.exception
    assert len(at.session_state['wardrobe'])==6
    assert all(i['source']=='manual_example' for i in at.session_state['wardrobe'])

def test_outfit_failure_clears_previous_success(monkeypatch):
    at=fixture_app(monkeypatch)
    control(at.radio,'Разделы').set_value('Мой гардероб').run()
    control(at.button,'Добавить учебный набор').click().run()
    control(at.radio,'Разделы').set_value('Собрать образ').run()
    control(at.button,'Собрать образ').click().run()
    assert not at.exception and at.session_state['outfit_result'].complete
    def timeout(*a,**k):
        raise requests.Timeout('explicit test timeout')
    monkeypatch.setattr(requests,'post',timeout)
    control(at.button,'Собрать образ').click().run()
    assert not at.exception and at.session_state['outfit_result'] is None
    assert at.session_state['outfit_error']['code']=='timeout'
    assert at.session_state['history'][-1]['status']=='error'
    assert not any(s.value=='Комплект собран' for s in at.success)
