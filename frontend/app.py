# frontend/app.py
import os
from datetime import datetime, timezone
from time import perf_counter
import pandas as pd
import streamlit as st
from api_client import request_prediction, ApiClientError

st.set_page_config(page_title="Умный гардероб — атрибуты одежды")
st.title("Умный гардероб")
st.caption("Учебная система. Не используется для автоматических решений.")
api_url = os.getenv("API_URL", "http://127.0.0.1:8000")
token = os.getenv("API_TOKEN", "")
st.session_state.setdefault("history", [])

with st.form("cnn"):
    image_path = st.text_input(
        "Путь к изображению (на сервере)",
        value="tests/sample.jpg",
    )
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
            if exc.retry_after:
                st.info(f"Рекомендация Retry-After: {exc.retry_after}")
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
                st.json(result.attributes.model_dump())
            else:
                st.write("Атрибуты не предоставлены.")

            if result.confidence is not None:
                st.metric("Уверенность", f"{result.confidence:.3f}")
            else:
                st.write("Численная уверенность не предоставлена.")

            st.write("Источник:", result.source)
            st.write("Версия модели:", result.model_version)
            st.write("ID обращения:", str(result.trace_id))
            if m is not None:
                st.write("Время ответа сервера:", m.timestamp_utc.isoformat())
                st.write("Длительность на сервере, мс:", m.latency_ms)

            row.update(
                status="degraded" if degraded else "success",
                confidence=result.confidence,
                source=result.source,
                model_version=result.model_version,
                trace_id=str(result.trace_id),
                needs_human_review=result.needs_human_review,
            )
        finally:
            row["client_ms"] = (perf_counter() - started) * 1000
            st.session_state["history"].append(row)

st.subheader("История текущего сеанса")
if st.button("Очистить историю"):
    st.session_state["history"] = []