import os
from datetime import datetime, timezone
from time import perf_counter
import pandas as pd
import streamlit as st
from api_client import request_prediction, request_outfit, save_wardrobe, ApiClientError

st.set_page_config(page_title="Умный гардероб — атрибуты одежды")
st.title("Умный гардероб")
st.caption("Учебная система. Не используется для автоматических решений.")
api_url = os.getenv("API_URL", "http://127.0.0.1:8000")
token = os.getenv("API_TOKEN", "")
default_image_path = os.getenv("SAMPLE_IMAGE_PATH", "tests/test_image1.jpg")
st.session_state.setdefault("history", [])

st.subheader("Определение атрибутов одежды")
with st.form("cnn"):
    image_path = st.text_input("Путь к изображению (на сервере)", value=default_image_path)
    submitted = st.form_submit_button("Определить атрибуты")

if submitted:
    image_path = image_path.strip()
    if not image_path:
        st.error("Введите путь к изображению")
    else:
        payload = {"image_path": image_path}
        row = {"requested_at": datetime.now(timezone.utc).isoformat(), **payload}
        started = perf_counter()
        try:
            with st.spinner("Выполняется инференс"):
                result = request_prediction(api_url, token, payload)
        except ApiClientError as exc:
            st.error(exc.message)
            st.warning("Результат по этому обращению не сформирован.")
            row.update(status="error", error_code=exc.code)
        else:
            m = result.metadata
            degraded = bool(m and m.degraded)
            if degraded:
                st.warning("Резервный режим. Нужна дополнительная проверка.")
            elif result.needs_human_review:
                st.warning("Модель не уверена — требуется ручная проверка.")
            else:
                st.info("Атрибуты определены моделью.")

            if result.attributes is not None:
                st.write("Определенные атрибуты:")
                attrs_dict = result.attributes.model_dump()
                df_attrs = pd.DataFrame(list(attrs_dict.items()), columns=["Атрибут", "Значение"])
                st.dataframe(df_attrs, hide_index=True)
            else:
                st.write("Атрибуты не предоставлены.")

            if result.confidence is not None:
                st.metric("Уверенность", f"{result.confidence:.3f}")
            
            st.write("Источник:", result.source)
            st.write("Версия модели:", result.model_version)
            st.write("ID обращения:", str(result.trace_id))
            
            row.update(status="degraded" if degraded else "success", confidence=result.confidence, source=result.source, trace_id=str(result.trace_id))
        finally:
            row["client_ms"] = (perf_counter() - started) * 1000
            st.session_state["history"].append(row)

st.divider()
st.subheader("Гардеробом")

if "user_id" not in st.session_state:
    st.session_state["user_id"] = "user_demo_01"

st.write(f"Ваш ID пользователя: `{st.session_state['user_id']}`")

with st.form("save_wardrobe_form"):
    st.write("Сохранить вещь в гардероб")
    save_image_path = st.text_input("Путь к изображению для сохранения", value=default_image_path)
    save_submitted = st.form_submit_button("Сохранить вещь в БД")

if save_submitted:
    try:
        with st.spinner("Определяем атрибуты"):
            cnn_res = request_prediction(api_url, token, {"image_path": save_image_path})
        if cnn_res.attributes:
            payload = {
                "user_id": st.session_state["user_id"],
                "image_path": save_image_path,
                **cnn_res.attributes.model_dump()
            }
            with st.spinner("Сохраняем в БД"):
                save_res = save_wardrobe(api_url, token, payload)
            st.success(f"{save_res['message']} (ID вещи: {save_res['id']})")
        else:
            st.error("Нет атрибутов")
    except ApiClientError as e:
        st.error(f"Ошибка: {e.message}")

with st.form("outfit_form"):
    st.write("Собрать образ из вещей в гардеробе")
    query_json = st.text_area("Атрибуты для поиска", value='{"gender": 4, "season": 2, "usage": 1, "masterCategory": 1, "subCategory": 2, "articleType": 3, "baseColour": 4, "weather": 2}', height=100)
    outfit_submitted = st.form_submit_button("Собрать образ из БД")

if outfit_submitted:
    try:
        import json
        query_attrs = json.loads(query_json)
        payload = {"user_id": st.session_state["user_id"], "query_attrs": query_attrs}
        
        with st.spinner("Собираем образ"):
            outfit_res = request_outfit(api_url, token, payload)
        
        if outfit_res.items:
            st.success(f"Образ собран Модель: {outfit_res.model_version}")
            st.dataframe(pd.DataFrame(outfit_res.items))
        else:
            st.warning("Не удалось подобрать вещи")
    except ApiClientError as e:
        st.error(f"Ошибка: {e.message}")
    except Exception as e:
        st.error(f"Ошибка парсинга JSON: {e}")