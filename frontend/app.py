import hashlib
import os
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import pandas as pd
import streamlit as st

from frontend.api_client import ApiClientError, check_ready, request_outfit, request_prediction, upload_image
from frontend.catalog import EMOJI, ROLES, SEASONS, STYLES, demo_items, infer_role, label
from frontend.history import append_history, safe_csv, start_row
from frontend.images import prepare_image

st.set_page_config(page_title="Smart Wardrobe — умный гардероб", page_icon="👕",
                   layout="wide", initial_sidebar_state="collapsed")
st.markdown("""
<style>
.stApp{background:#f6f7f2;color:#263c2d}
.block-container{max-width:1120px;padding-top:4.2rem;padding-bottom:3rem}
h1{font-weight:550!important;letter-spacing:-1px;font-size:2.25rem!important}
h2,h3{font-weight:550!important;letter-spacing:-.3px}
[data-testid="stVerticalBlockBorderWrapper"]>div{background:#fff;border-radius:14px}
div[data-testid="stMetricValue"]{color:#3d6046}
.brand{display:flex;align-items:center;gap:9px;font-size:22px;font-weight:650;letter-spacing:-.6px;margin-bottom:6px}
hr{margin:1rem 0!important}[data-testid="stAppDeployButton"]{display:none}
.st-key-upload-card,.st-key-result-card,.st-key-outfit-options,.st-key-outfit-view{background:#fff;border-radius:14px}
.eyebrow{font-size:11px;letter-spacing:2px;color:#527257;margin:18px 0 5px}
.placeholder{min-height:230px;display:flex;align-items:center;justify-content:center;flex-direction:column;background:#eef1e9;border-radius:10px;color:#69776b;margin:8px 0 14px}
.placeholder .symbol{font-size:58px;margin-bottom:8px}
.item-placeholder{height:155px;display:flex;align-items:center;justify-content:center;font-size:58px;background:#eef1e9;border-radius:8px;margin-bottom:12px}
.table-scroll{overflow-x:auto;margin:12px 0}.wardrobe-table{width:100%;border-collapse:collapse;font-size:13px;border:0}.wardrobe-table th,.wardrobe-table td{text-align:left!important;padding:10px 8px;border:0;border-bottom:1px solid #e1e7dc;white-space:nowrap}.wardrobe-table th{color:#617267;font-weight:500}
small{color:#69776b}
</style>
""", unsafe_allow_html=True)

API_URL = os.getenv("API_URL","http://127.0.0.1:8001")
TOKEN = os.getenv("API_TOKEN","")
SAMPLES = Path(__file__).resolve().parent / "samples"
for key, value in {"history":[],"wardrobe":[],"saved_outfits":[],"latest_result":None,
                    "latest_error":None,"outfit_result":None,"outfit_error":None,
                    "current_digest":None,"new_item_id":"ITEM_"+uuid4().hex[:10]}.items():
    if key not in st.session_state:
        st.session_state[key]=value

@st.cache_data(ttl=5, show_spinner=False)
def service_ready(url):
    return check_ready(url)

brand, connection = st.columns([3,1])
with brand:
    st.markdown('<div class="brand">👕 Smart Wardrobe</div>',unsafe_allow_html=True)
    st.caption("Ваши вещи. Понятные характеристики. Готовые комплекты.")
with connection:
    st.caption("🟢 Модель готова" if service_ready(API_URL) else "🟠 Модель недоступна")
with st.container(key="navigation"):
    page = st.radio("Разделы",["Добавить вещь","Мой гардероб","Собрать образ","История"],
                    horizontal=True, key="section", label_visibility="collapsed")
st.divider()

def error_view(error):
    st.error(error["message"])
    st.warning("Результат по этому обращению не сформирован.")
    if error.get("retry_after"):
        st.info("Рекомендация сервера Retry-After: "+error["retry_after"])

def error_dict(exc):
    return dict(message=exc.message,code=exc.code,retry_after=exc.retry_after)

def display_table(data):
    frame=data if isinstance(data,pd.DataFrame) else pd.DataFrame(data)
    frame=frame.astype(object).where(pd.notna(frame),"—")
    st.markdown('<div class="table-scroll">'+frame.to_html(index=False,escape=True,classes="wardrobe-table",border=0)+'</div>',unsafe_allow_html=True)

def go(section):
    st.session_state.section=section

def thumbnail(item):
    if item.get("image"):
        st.image(item["image"],width="stretch")
    else:
        icon=EMOJI.get(item["role"],"👕")
        st.markdown('<div class="item-placeholder">'+icon+'</div>',unsafe_allow_html=True)

def remove_item(item_id):
    st.session_state.wardrobe=[i for i in st.session_state.wardrobe if i["item_id"]!=item_id]
    st.session_state.outfit_result=None

def add_examples():
    existing={i["item_id"] for i in st.session_state.wardrobe}
    extra=[i for i in demo_items() if i["item_id"] not in existing]
    st.session_state.wardrobe.extend(extra[:max(0,50-len(st.session_state.wardrobe))])
    st.session_state.outfit_result=None

def show_prediction(result):
    if result.degraded:
        st.warning("Резервный режим. Вещь нужно проверить вручную.")
        st.write("Характеристики и численная оценка отсутствуют.")
    else:
        labels=result.attribute_labels
        st.subheader(label(labels["articleType"]))
        if result.needs_human_review:
            st.warning("Модель не уверена в результате. Проверьте характеристики перед сохранением.")
        else:
            st.success("Распознавание выполнено")
        st.metric("Оценка модели",f"{result.confidence:.3f}".replace(".",","))
        st.caption("Эта оценка не гарантирует точность распознавания.")
        display_table([
            {"Характеристика":name,"Значение":label(labels[key])}
            for name,key in [("Категория","masterCategory"),("Подкатегория","subCategory"),
                ("Тип","articleType"),("Цвет","baseColour"),("Сезон","season"),("Назначение","usage")]
        ])
    st.caption("Источник: "+("резервное правило" if result.degraded else "модель")+
               " · Версия модели: "+result.model_version)
    with st.expander("Сведения об обращении"):
        st.write("Вещь:",result.item_id)
        st.write("ID обращения:",str(result.trace_id))
        st.write("Ответ сервера:",result.timestamp_utc.isoformat())
        st.write("Время расчёта:",f"{result.latency_ms:.1f} мс")
        st.write("Порог ручной проверки:",result.threshold_used)

if page=="Добавить вещь":
    st.markdown('<div class="eyebrow">ВАША ВЕЩЬ В ДЕТАЛЯХ</div>',unsafe_allow_html=True)
    st.title("Что на вашей фотографии?")
    st.write("Добавьте фотографию одной вещи — модель определит её характеристики.")
    left,right=st.columns([1,1],gap="large")
    raw=None
    filename=""
    normalized=None
    input_error=None
    with left:
        with st.container(border=True,key="upload-card"):
            st.subheader("Фотография вещи")
            source=st.radio("Источник фото",["Своя фотография","Пример из проекта"],horizontal=True)
            if source=="Своя фотография":
                uploaded=st.file_uploader("Выберите JPEG или PNG",type=["jpg","jpeg","png"],
                                         help="До 5 МБ и 20 мегапикселей. Фото передаётся локальному серверу.")
                if uploaded is not None:
                    raw,filename=uploaded.getvalue(),uploaded.name
            else:
                chosen=st.selectbox("Пример",["test_image1.jpg","test_image2.jpg"])
                raw=(SAMPLES/chosen).read_bytes()
                filename=chosen
            if raw:
                try:
                    normalized=prepare_image(raw)
                    st.image(normalized,width="stretch")
                except ApiClientError as exc:
                    input_error=exc
                    st.error(exc.message)
            else:
                st.markdown('<div class="placeholder"><span class="symbol">📷</span>Здесь будет ваша фотография</div>',unsafe_allow_html=True)
            digest=hashlib.sha256(raw or b"").hexdigest()
            if st.session_state.current_digest!=digest:
                if st.session_state.current_digest is not None:
                    st.session_state.new_item_id="ITEM_"+uuid4().hex[:10]
                st.session_state.latest_result=None
                st.session_state.latest_error=None
                st.session_state.current_digest=digest
            with st.form("recognition"):
                with st.expander("Номер вещи"):
                    item_id=st.text_input("ID вещи",value=st.session_state.new_item_id,
                        help="Буквы A–Z, цифры, дефис или подчёркивание, до 64 символов.")
                submitted=st.form_submit_button("Распознать вещь",type="primary",width="stretch")
            st.caption("Модель обрабатывает фото на сервере. Гардероб хранится в текущем сеансе.")
    if submitted:
        st.session_state.latest_result=None
        st.session_state.latest_error=None
        row=start_row("recognition",item_id=item_id,filename=filename)
        started=perf_counter()
        try:
            if input_error: raise input_error
            if normalized is None:
                raise ApiClientError("input","Сначала выберите фотографию.")
            import re
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",item_id):
                raise ApiClientError("input","Номер вещи: 1–64 символа, латинские буквы, цифры, _ или -.")
            with st.spinner("Распознаём вещь…"):
                receipt=upload_image(API_URL,TOKEN,normalized)
                result=request_prediction(API_URL,TOKEN,{"item_id":item_id,"image_path":receipt.image_path})
            st.session_state.latest_result=result
            row.update(status="degraded" if result.degraded else "success",confidence=result.confidence,
                       decision=result.decision,source=result.source,model_version=result.model_version,
                       trace_id=str(result.trace_id),server_ms=result.latency_ms)
        except ApiClientError as exc:
            st.session_state.latest_error=error_dict(exc)
            row.update(status="error",error_code=exc.code)
        finally:
            row["client_ms"]=(perf_counter()-started)*1000
            append_history(st.session_state.history,row)
    with right:
        with st.container(border=True,key="result-card"):
            st.subheader("Результат распознавания")
            if st.session_state.latest_error:
                error_view(st.session_state.latest_error)
            elif st.session_state.latest_result is not None:
                result=st.session_state.latest_result
                show_prediction(result)
                if not result.degraded:
                    labels=result.attribute_labels
                    guessed=infer_role(labels)
                    season={"Winter":"winter","Summer":"summer","Fall":"demi","Spring":"demi"}.get(labels["season"],"all")
                    st.divider()
                    st.write("Проверьте данные перед добавлением")
                    with st.form("save_"+str(result.trace_id)):
                        name=st.text_input("Название вещи",value=label(labels["articleType"]),max_chars=100)
                        role=st.selectbox("Категория в гардеробе",list(ROLES),index=list(ROLES).index(guessed),format_func=ROLES.get)
                        season_value=st.selectbox("Сезон",list(SEASONS),index=list(SEASONS).index(season),format_func=SEASONS.get)
                        style=st.selectbox("Стиль",list(STYLES),format_func=STYLES.get)
                        open_shoes=st.checkbox("Открытая обувь (например, сандалии)",value=labels["articleType"] in ("Sandals","Flip Flops"))
                        save=st.form_submit_button("Сохранить в гардероб",type="primary",width="stretch")
                    if save:
                        if not name.strip():
                            st.error("Укажите название вещи.")
                        elif len(st.session_state.wardrobe)>=50 and not any(i["item_id"]==result.item_id for i in st.session_state.wardrobe):
                            st.error("В сеансе можно хранить до 50 вещей.")
                        else:
                            item=dict(item_id=result.item_id,name=name.strip(),role=role,season=season_value,style=style,
                                open_shoes=open_shoes,available=True,image=normalized,source="ml_model",manual=True,
                                corrected=name.strip()!=label(labels["articleType"]) or role!=guessed or season_value!=season)
                            st.session_state.wardrobe=[i for i in st.session_state.wardrobe if i["item_id"]!=result.item_id]+[item]
                            st.session_state.outfit_result=None
                            st.success("Вещь добавлена в гардероб")
                            st.button("Открыть мой гардероб",on_click=go,args=("Мой гардероб",))
            else:
                st.info("Здесь появятся характеристики после распознавания.")

elif page=="Мой гардероб":
    st.markdown('<div class="eyebrow">ВАША КОЛЛЕКЦИЯ</div>',unsafe_allow_html=True)
    st.title("Мой гардероб")
    st.write("Выбирайте вещи, которые можно использовать в образах.")
    c1,c2=st.columns([3,1])
    c1.caption(f"Вещей в сеансе: {len(st.session_state.wardrobe)} · доступны: {sum(i['available'] for i in st.session_state.wardrobe)}")
    c2.button("Добавить вещь",on_click=go,args=("Добавить вещь",),width="stretch")
    with st.expander("Учебный набор для проверки подбора"):
        st.caption("Шесть вещей, заданных вручную. Они не являются результатами распознавания.")
        st.button("Добавить учебный набор",on_click=add_examples)
    if not st.session_state.wardrobe:
        st.info("Гардероб пуст. Добавьте фотографию вещи или учебный набор.")
    for start in range(0,len(st.session_state.wardrobe),3):
        columns=st.columns(3)
        for col,item in zip(columns,st.session_state.wardrobe[start:start+3]):
            with col:
                with st.container(border=True):
                    thumbnail(item)
                    st.text(item["name"])
                    st.caption(ROLES[item["role"]]+" · "+SEASONS[item["season"]])
                    st.caption("Учебный пример · введено вручную" if item["source"]=="manual_example" else
                               "Модель + ручное исправление" if item.get("corrected") else
                               "Результат модели · подтверждено пользователем")
                    available=st.checkbox("Использовать в образах",value=item["available"],key="available_"+item["item_id"])
                    if available!=item["available"]:
                        item["available"]=available
                        st.session_state.outfit_result=None
                    st.button("Удалить",key="delete_"+item["item_id"],on_click=remove_item,args=(item["item_id"],))
    st.button("Перейти к подбору образа",type="primary",on_click=go,args=("Собрать образ",))

elif page=="Собрать образ":
    st.markdown('<div class="eyebrow">СТИЛЬ ИЗ ВАШИХ ВЕЩЕЙ</div>',unsafe_allow_html=True)
    st.title("Что надеть сегодня?")
    st.write("Выберите повод и погоду. Подберём комплект из вашего гардероба.")
    left,right=st.columns([1,2],gap="large")
    items_by_id={i["item_id"]:i for i in st.session_state.wardrobe}
    with left:
        with st.container(border=True,key="outfit-options"):
            st.subheader("Условия подбора")
            with st.form("outfit"):
                occasion=st.selectbox("Повод",["casual","work","walk"],format_func={"casual":"На каждый день","work":"На работу","walk":"На прогулку"}.get)
                temperature=st.number_input("Температура на улице, °C",min_value=-50.0,max_value=50.0,value=12.0,step=1.0)
                rain=st.checkbox("Ожидается дождь")
                excluded=st.multiselect("Исключить вещи",list(items_by_id),format_func=lambda key:items_by_id[key]["name"])
                build=st.form_submit_button("Собрать образ",type="primary",width="stretch")
            st.caption("Комплект из ваших вещей с учётом категории, сезона и повода. Подбор по правилам.")
    if build:
        st.session_state.outfit_result=None
        st.session_state.outfit_error=None
        row=start_row("outfit",temperature=temperature,occasion=occasion,rain=rain)
        started=perf_counter()
        try:
            if not items_by_id:
                raise ApiClientError("input","Сначала добавьте вещи в гардероб.")
            fields=["item_id","name","role","season","style","available","open_shoes"]
            payload={"items":[{k:i[k] for k in fields} for i in st.session_state.wardrobe],
                     "temperature":temperature,"occasion":occasion,"rain":rain,"exclude_item_ids":excluded}
            with st.spinner("Подбираем комплект…"):
                result=request_outfit(API_URL,TOKEN,payload)
            st.session_state.outfit_result=result
            row.update(status="success" if result.complete else "incomplete",decision="complete" if result.complete else "incomplete",
                       source="rules",model_version=result.policy_version,trace_id=str(result.trace_id))
        except ApiClientError as exc:
            st.session_state.outfit_error=error_dict(exc)
            row.update(status="error",error_code=exc.code)
        finally:
            row["client_ms"]=(perf_counter()-started)*1000
            append_history(st.session_state.history,row)
    with right:
        with st.container(border=True,key="outfit-view"):
            st.subheader("Ваш образ")
            if st.session_state.outfit_error:
                error_view(st.session_state.outfit_error)
            elif st.session_state.outfit_result is not None:
                result=st.session_state.outfit_result
                if result.complete:
                    st.success("Комплект собран")
                else:
                    st.warning("Комплект неполный. Не хватает: "+", ".join(ROLES[k] for k in result.missing_categories))
                selected=[items_by_id[key] for key in result.item_ids if key in items_by_id]
                for start in range(0,len(selected),2):
                    columns=st.columns(2)
                    for col,item in zip(columns,selected[start:start+2]):
                        with col:
                            thumbnail(item)
                            st.text(item["name"])
                            st.caption(ROLES[item["role"]])
                for warning in result.warnings:
                    st.info(warning)
                st.caption(result.explanation)
                st.caption("Источник: правила · Версия правил: "+result.policy_version)
                st.caption("ID обращения: "+str(result.trace_id))
                if st.button("Сохранить образ",disabled=not result.complete,width="stretch"):
                    if not any(s["outfit_id"]==str(result.outfit_id) for s in st.session_state.saved_outfits):
                        st.session_state.saved_outfits.append({"outfit_id":str(result.outfit_id),"names":[i["name"] for i in selected]})
                        st.session_state.saved_outfits=st.session_state.saved_outfits[-20:]
                    st.success("Образ сохранён в текущем сеансе")
                display_table([{"Вещь":i["name"],"Категория":ROLES[i["role"]],"Сезон":SEASONS[i["season"]]} for i in selected])
            else:
                st.info("Готовый комплект и список одежды появятся здесь.")
    if st.session_state.saved_outfits:
        st.subheader("Сохранённые образы")
        for saved in st.session_state.saved_outfits:
            st.text(" · ".join(saved["names"]))
else:
    st.markdown('<div class="eyebrow">ВАШИ ОБРАЩЕНИЯ</div>',unsafe_allow_html=True)
    st.title("История сеанса")
    st.write("Успешные и ошибочные обращения. Последние 100 записей.")
    history=st.session_state.history
    if history:
        names={"requested_at":"Время UTC","action":"Действие","item_id":"Вещь","filename":"Файл",
            "status":"Статус","confidence":"Оценка","source":"Источник","model_version":"Версия",
            "trace_id":"ID обращения","error_code":"Код ошибки","temperature":"Температура",
            "occasion":"Повод","rain":"Дождь","decision":"Решение","server_ms":"Сервер, мс","client_ms":"Всего, мс"}
        frame=pd.DataFrame(history).rename(columns=names)
        translations={"Действие":{"recognition":"Распознавание","outfit":"Подбор образа"},
            "Статус":{"success":"Готово","error":"Ошибка","degraded":"Резервный режим","incomplete":"Неполный комплект"},
            "Источник":{"ml_model":"Модель","fallback_rule":"Резервное правило","rules":"Правила"},
            "Решение":{"classified":"Распознано","manual_check":"Ручная проверка","complete":"Собран","incomplete":"Неполный"},
            "Повод":{"casual":"На каждый день","work":"На работу","walk":"На прогулку"}}
        for column,values in translations.items():
            frame[column]=frame[column].replace(values)
        frame["Время UTC"]=pd.to_datetime(frame["Время UTC"],utc=True).dt.strftime("%d.%m %H:%M:%S")
        display_table(frame)
        c1,c2=st.columns([1,1])
        c1.download_button("Скачать CSV",data=safe_csv(history),file_name="wardrobe-history.csv",
                           mime="text/csv",width="stretch")
        if c2.button("Очистить историю",width="stretch"):
            st.session_state.history=[]
            st.rerun()
    else:
        st.info("История пока пуста. Выполните распознавание или соберите образ.")
st.divider()
st.caption("Учебный проект · Гардероб, образы и история хранятся только в текущем сеансе. "
           "После закрытия или перезапуска сеанс может быть потерян.")
