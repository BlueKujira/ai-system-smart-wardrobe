# ai-system-smart-wardrobe

### Бизнес-цель ###
Сервис предназначен для определения атрибутов одежды по изображению, хранения гардероба и подбора вещей по заданным атрибутам. Учёт актуальной погоды и персональных предпочтений остаётся бизнес-целью: погодного API и отдельного профиля предпочтений нет; `query_attrs` задаёт клиент.

#### Конечный пользователь 
Клиент - получает готовые рекомендации образов.

### Метрики эффективности
Все показатели ниже — целевые, их достижение текущей реализацией не подтверждено измерениями.

#### Метрики бизнес-процесса
- Сокращение времени подбора образа пользователем с 20 минут до 40 секунд
- Снижение количества лишних покупок за счет рекомендаций.

#### Технические метрики
- Время ответа сервиса < 200 мс.
- Доступность сервиса — 99.9%.

#### Метрики бизнес-процесса
- F1-score >= 0.65.
- Precision >= 0.68.

### Границы системы (Scope)
- Реализованы: валидация запросов, CNN-инференс атрибутов, JSON-логирование, хранение вещей и фактов CNN-инференса в SQLite, Streamlit-интерфейс и код Transformer для подбора образа.
- Вне текущей реализации: автоматическое получение погоды, профиль предпочтений, интеграция с ERP, Email-уведомления, PostgreSQL, MinIO/S3 и Prometheus/Grafana.
- Основной API: `app/main.py` (`uvicorn app.main:app --host 0.0.0.0 --port 8000` из корня репозитория). Streamlit: `streamlit run frontend/app.py`; клиент использует `API_URL` и `API_TOKEN`, сервер — `APP_DEMO_TOKEN`. Для работы нужны соответствующие зависимости и локальные артефакты.
- Текущий `dockerfile` запускает старый `app.app:app`, где есть `/predict`, но нет новых `/api/v1/*` маршрутов. Он не запускает Streamlit. Старый обработчик также создаёт `CNNResult` без обязательного `image_path`. Описание контрактов ниже относится к `app.main:app`; существующий Docker-образ не обеспечивает этот контракт.
- `app/requirements.txt` не включает Streamlit, MLflow, DVC и используемые пайплайном scikit-learn/Pandera/Parquet-зависимости; установка только этого списка не покрывает весь проект.

### Таблица требований
| Тип требования | Формулировка требования | Критерий приемки |
|------|-----|-----|
| Функциональное (FR-01) | Загрузка гардероба | Реализовано сохранение пути к файлу на сервере и восьми числовых атрибутов через POST `/api/v1/wardrobe`. Загрузка файла по HTTP не реализована. |
| Функциональное (FR-02) | Получение рекомендации | POST `/api/v1/outfit` выбирает вещи из SQLite по `user_id` и `query_attrs`; автоматическая текущая погода и профиль предпочтений — целевое расширение. Для подбора нужны веса Transformer. |
| Функциональное (FR-03) | Фильтрация невалидных данных | Ошибки Pydantic-схемы возвращают 422; некорректный путь/изображение в CNN — 400 при доступной модели; пустой или слишком большой гардероб — 400 при доступном Transformer. |
| Функциональное (FR-04) | Fallback на человека | CNN выставляет `needs_human_review` при уверенности < 0.50, Transformer — при пустом результате. Ответ оператора не реализован и остаётся целью. |
| Нефункциональное (NFR-01) | Производительность | Цель: время отклика API не более 200 мс; достижение не подтверждено. |
| Нефункциональное (NFR-02) | Воспроизводимость | CNN-ответ содержит `model_version`, `trace_id` и `metadata`; ответ подбора — `model_version` без ID запроса; сохранение вещи — `id` и `message`. Единые метаданные всех ответов остаются целью. |
| Нефункциональное (NFR-03) | Безопасность | Анонимизация — целевое требование: `user_id` сохраняется в SQLite без хэширования; изоляция пользователей по токену не реализована. |

### Контекстная диаграмма
```mermaid
flowchart LR
    User[Пользователь / Streamlit-клиент] -->|HTTP REST: путь и атрибуты| System[Умный Гардероб]
    System -->|JSON: атрибуты / выбранные вещи| User

    System -->|Чтение и запись гардероба и CNN-инференса| CorpDB[(Локальная SQLite)]
    System -.->|Целевое расширение| AlertSystem[Email-уведомления: не реализованы]
    System -->|JSON-логи в stdout| Monitoring[Локальное логирование]
```

### Описание информационных потоков
| Поток | Протокол | Частота обращений | Формат полезной нагрузки |
| :--- | :--- | :--- | :--- |
| Пользователь → Система | HTTP REST, Bearer для POST | По запросу | JSON с путём к изображению или атрибутами |
| Система → Пользователь | HTTP REST | По запросу | JSON |
| Система → SQLite | SQL через SQLAlchemy/aiosqlite | Сохранение/чтение вещей; фоновая запись CNN-инференса | SQL-запрос |
| Система → Сервис уведомлений | Не реализован; целевое расширение | Не настроена | Не определён |
| Система → Логи | stdout | При инференсе и событиях сервиса | JSON; HTTP pull и scrape каждые 15 секунд не реализованы |

### Компонентная декомпозиция 
```mermaid
flowchart TB
    Client[Внешний клиент / Streamlit] -->|POST /api/v1/predict, /api/v1/wardrobe, /api/v1/outfit| API[FastAPI app.main]

    subgraph AppContainer [Основное приложение FastAPI]
        API --> Auth[Bearer и MemoryRateLimiter]
        Auth --> Validator[Pydantic Request Validator]
        Validator --> Preprocessing[Pillow и NumPy / числовые атрибуты]
        Preprocessing --> InferenceEngine[CNN TensorFlow / Transformer PyTorch]
        InferenceEngine --> BusinessLogic[CNNService / OutfitService]
    end

    subgraph ArtifactStore [Хранилище моделей]
        InferenceEngine -.->|Загрузка локальных артефактов| ModelFile[(app/model и app/artifacts)]
    end

    subgraph DataStore [Слой персистентности]
        BusinessLogic -->|Вещи и факты CNN-инференса| AppDB[(SQLite wardrobe.db)]
    end

    subgraph ObservabilityStack [Контур наблюдаемости]
        API -->|GET /health и /ready| MetricsEndpoint[Состояние CNN; /metrics отсутствует]
        BusinessLogic -->|Событие inference| LogsOutput[JSON Logger]
    end

    BusinessLogic -->|HTTP 200: JSON Response| Client
```

### Описание компонентов
| Компонент | Назначение | Технологии |
| :--- | :--- | :--- |
| API Gateway | Маршрутизация, Bearer-аутентификация, лимит запросов. | FastAPI + Uvicorn |
| Модуль валидации | Проверка типов и диапазонов атрибутов; `query_attrs` проверяется только как словарь целых чисел. | Pydantic |
| Модуль предобработки | RGB, resize, нормализация пикселей /255; числовые атрибуты для Transformer. | Pillow, NumPy, PyTorch |
| Модуль инференса | CNN определяет атрибуты; Transformer выбирает вещи из гардероба. | TensorFlow/Keras, PyTorch |
| Прикладная логика | Порог уверенности CNN, флаг ручной проверки, выбор и декодирование вещей. | Python |
| Слой хранения | Вещи и факты CNN-инференса; история носки и сохранение результатов подбора не реализованы. | SQLite, SQLAlchemy, aiosqlite |
| Хранилище артефактов | Локальные веса и mappings; DVC-пайплайн и логирование артефактов подготовки данных в MLflow. MinIO/S3 не подключены. | Локальные каталоги, joblib, DVC, MLflow |
| Модуль наблюдаемости | JSON-логи, health/readiness; Prometheus и `/metrics` отсутствуют. | logging |

### Таблица компонентов
| Компонент | Назначение модуля | Входные данные | Выходные данные | Используемые библиотеки |
| :--- | :--- | :--- | :--- | :--- |
| app/main.py | Основной HTTP API, зависимости, загрузка сервисов | HTTP Request | HTTP Response | fastapi |
| app/schemas.py | CNN, гардероб, запрос и результат подбора | JSON | Типизированный объект | pydantic |
| app/security.py, app/limiter.py | Bearer-токен и лимит по client_id | Authorization | Client или HTTP-ошибка | fastapi, secrets, collections, threading |
| app/preprocessing.py | Загрузка RGB, resize, нормализация | Путь к изображению на сервере | NumPy array | Pillow, numpy |
| app/inference.py | CNN-инференс атрибутов и средней уверенности | Массив изображения | Числовые атрибуты и confidence | tensorflow, numpy |
| app/service.py | CNN-пайплайн, weather из season, порог 0.50 | CNNRequest | CNNResult | Python, joblib |
| app/outfit_service.py, app/wardrobe_selector.py | Transformer, выбор уникальных вещей; лимиты из checkpoint (по умолчанию 50 вещей и 5 слотов) | query_attrs и гардероб | OutfitResult со score вещей | torch |
| app/db.py | Хранение вещей и CNN-инференса, декодирование mappings | Данные вещи / trace_id / user_id | Записи SQLite, гардероб | sqlalchemy, aiosqlite |
| app/logger.py | JSON-логирование в stdout | События и extra_data | JSON-строка | logging, json |
| frontend/app.py, frontend/api_client.py | Streamlit-интерфейс и HTTP-клиент | Путь, атрибуты, API_URL, API_TOKEN | Таблицы атрибутов и образа | streamlit, pandas, requests, pydantic |
| app/pipeline.py, app/dvc.yaml | Подготовка/валидация данных, train/test split и учёт артефактов | CSV | Parquet, mappings, preprocessor, отчёт | pandas, scikit-learn, joblib, MLflow, DVC |

### Спецификация контрактов REST API
#### Заголовки ####
```http
Content-Type: application/json
Authorization: Bearer <APP_DEMO_TOKEN>
```

Все три POST-маршрута ниже требуют Bearer-токен. `/api/v1/recommend` в основном API отсутствует.

| Метод и путь | Назначение | Тело запроса |
| :--- | :--- | :--- |
| POST `/api/v1/predict` | Определение атрибутов CNN | `CNNRequest` |
| POST `/api/v1/wardrobe` | Сохранение вещи в SQLite | `WardrobeItemCreate` |
| POST `/api/v1/outfit` | Подбор вещей из SQLite | `OutfitRequest` |

Схемы из `app/schemas.py`:

```python
from pydantic import BaseModel, Field

class CNNRequest(BaseModel):
    image_path: str = Field(min_length=1, max_length=500)

class WardrobeItemCreate(BaseModel):
    user_id: str = Field(min_length=1, max_length=36)
    image_path: str
    gender: int = Field(ge=0, le=4)
    masterCategory: int = Field(ge=0, le=6)
    subCategory: int = Field(ge=0, le=44)
    articleType: int = Field(ge=0, le=140)
    baseColour: int = Field(ge=0, le=45)
    season: int = Field(ge=0, le=3)
    usage: int = Field(ge=0, le=7)
    weather: int = Field(ge=0, le=3)

class OutfitRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=36)
    query_attrs: dict[str, int] = Field(description="Атрибуты для поиска")
```

Примеры запросов (путь должен быть доступен процессу backend; файл не передаётся):

```json
{"image_path": "tests/test_image1.jpg"}
```

```json
{
  "user_id": "USER_1024",
  "image_path": "tests/test_image1.jpg",
  "gender": 3, "masterCategory": 1, "subCategory": 38,
  "articleType": 132, "baseColour": 44,
  "season": 2, "usage": 0, "weather": 2
}
```

```json
{
  "user_id": "USER_1024",
  "query_attrs": {
    "gender": 3, "masterCategory": 1, "subCategory": 38,
    "articleType": 132, "baseColour": 44,
    "season": 2, "usage": 0, "weather": 2
  }
}
```

Transformer ожидает все восемь ключей в `query_attrs` и индексы в пределах embeddings загруженной модели. Pydantic не проверяет наличие этих ключей и их диапазоны: пропущенный ключ/некорректный индекс может привести к 503 при подборе. Числовые категории связаны с `app/model/mappings.json`; CNN дополняет `weather` из `season`, а не из погодного сервиса.

#### Схема успешного ответа (200 OK) ####
```python
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

class CNNAttributes(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    gender: int = Field(ge=0, le=4)
    masterCategory: int = Field(ge=0, le=6)
    subCategory: int = Field(ge=0, le=44)
    articleType: int = Field(ge=0, le=140)
    baseColour: int = Field(ge=0, le=45)
    season: int = Field(ge=0, le=3)
    usage: int = Field(ge=0, le=7)
    weather: int = Field(ge=0, le=3)

class Metadata(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    model_version: str
    latency_ms: float = Field(ge=0)
    timestamp_utc: datetime
    source: str
    degraded: bool

class CNNResult(BaseModel):
    trace_id: str
    image_path: str
    source: str
    attributes: CNNAttributes | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    model_version: str
    needs_human_review: bool
    metadata: Metadata | None = None

class WardrobeItemResponse(BaseModel):
    id: int
    message: str

class OutfitResult(BaseModel):
    items: list[dict]
    model_version: str
    needs_human_review: bool
```

`/predict` возвращает `CNNResult`, `/wardrobe` — `WardrobeItemResponse`, `/outfit` — `OutfitResult`. Успешный подбор содержит выбранные вещи с `id`, `image_path`, атрибутами и `score`; атрибуты декодируются в названия при наличии mappings. `score` — значение вероятности выбора, а не измеренная точность модели. Поля `recommendation`, `request_id`, `needs_user_feedback` и общая `confidence` подбора не предусмотрены.

#### Пример тела успешного ответа ####
Иллюстративный ответ POST `/api/v1/predict`; значения атрибутов и задержки не являются результатом замера:

```json
{
  "trace_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "image_path": "tests/test_image1.jpg",
  "source": "ml_model",
  "attributes": {
    "gender": 3, "masterCategory": 1, "subCategory": 38,
    "articleType": 132, "baseColour": 44,
    "season": 2, "usage": 0, "weather": 2
  },
  "confidence": 0.87,
  "model_version": "v1.0.0",
  "needs_human_review": false,
  "metadata": {
    "model_version": "v1.0.0",
    "latency_ms": 12.4,
    "timestamp_utc": "2026-11-30T00:00:00Z",
    "source": "ml_model",
    "degraded": false
  }
}
```

Ответ сохранения вещи:

```json
{"id": 1, "message": "Вещь добавлена в гардероб"}
```

При резервном CNN-ответе `source="fallback_rule"`, `confidence=null`, `needs_human_review=true`, `metadata.degraded=true`; атрибуты задаются фиксированным правилом и требуют проверки.

#### Спецификация ошибок валидации (400 / 422 Bad Request) ####
Стандартный ответ FastAPI/Pydantic 422 при отсутствии обязательного поля (детали могут зависеть от версии):

```json
{
  "detail": [
    {
      "type": "missing",
      "loc": ["body", "image_path"],
      "msg": "Field required",
      "input": {}
    }
  ]
}
```

400 для отсутствующего файла при доступной CNN:

```json
{
  "detail": {
    "message": "Файл не найден",
    "trace_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d"
  }
}
```

Общего формата `error="VALIDATION_FAILED"` нет. `detail` бывает строкой, объектом или списком:
- 401 — токен отсутствует/неверен (`WWW-Authenticate: Bearer`).
- 403 — запрет `can_predict` (в текущем demo-клиенте разрешение включено).
- 429 — исчерпан лимит (`Retry-After` в секундах).
- 503 — не настроен `APP_DEMO_TOKEN`, не загружена требуемая модель или произошла ошибка подбора.
- 400 — ошибки изображения, сохранения вещи, пустой/слишком большой гардероб при доступном соответствующем сервисе.

---

### Системные эндпоинты

#### GET /health — проверка состояния сервиса ####
```json
{"status": "ok", "model_version": "v1.0.0"}
```

`GET /health` не требует токен и возвращает 200: `status="ok"` при загруженной CNN, иначе `"degraded"`. Полей uptime и `model_loaded` в нём нет.

`GET /ready` также без токена: 200 `{"status":"ready","model_loaded":true}` при доступной CNN, иначе 503 `{"detail":"Модель не готова"}`. Обе проверки отражают состояние CNN и не подтверждают готовность Transformer или БД. Эндпоинт `GET /metrics` отсутствует.

### ADR-01: Выбор режима инференса (Synchronous REST API vs Asynchronous Message Queue)

- **Статус:** Принято (Accepted)
- **Контекст:** 
  Сервис «Умный гардероб» получает JSON-запрос от Streamlit или другого HTTP-клиента: путь к изображению для CNN либо user_id и query_attrs для подбора из гардероба. Пользователь ожидает ответ в режиме реального времени. Альтернатива — асинхронная обработка через очередь сообщений — потребовала бы отдельной обработки, усложнила бы структуру и увеличила задержку ответа.
- **Рассмотренные альтернативы:**
    **Synchronous REST API (FastAPI + Uvicorn)** — клиент отправляет запрос и ждёт ответа.
    **Asynchronous Message Queue (RabbitMQ / Kafka)** — клиент публикует задачу, сервис обрабатывает её в фоне и возвращает результат через callback или polling.
- **Решение:** 
  Выбран Synchronous REST API на FastAPI.
- **Обоснование:** 
  Для задачи подбора образа целевая задержка в 200 мс приемлема (достижение не измерено), а пользователь ожидает мгновенного ответа. Асинхронная очередь бы усложнила бы отладку и потребовала бы отдельного сервиса-брокера. FastAPI обеспечивает высокую производительность, автоматическую документацию и простоту тестирования.
- **Последствия:**
    **Преимущества:** простота реализации, низкая задержка, лёгкая отладка, автоматическая валидация через Pydantic.
    **Риски:** Если будут большие запросы, их придётся обрабатывать отдельно.

  ### ADR-02: Стратегия хранения и версионирования моделей и артефактов

- **Статус:** Принято (Accepted)
- **Контекст:** 
  ML-модели требуют версионирования при обновлении. Ежемесячное переобучение — целевой процесс; автоматическое расписание не реализовано. Каждое обновление создаёт новую версию весов модели, которые могут весить много. Возникает вопрос: где хранить артефакты модели, чтобы обеспечить воспроизводимость и возможность отката?
- **Рассмотренные альтернативы:**
    **Хранение весов модели в Git** — просто, но репозиторий замедляется.
    **Хранение в S3-хранилище (MinIO) + DVC-файлы в Git** — веса лежат отдельно, в Git ссылки. Воспроизводимость по хэшу.
- **Решение:** 
  Фактически сервис загружает артефакты из локальных каталогов: CNN — `app/model/fashion_model.keras`, mappings — `app/model/mappings.json`, препроцессор — `app/artifacts/preprocessor.joblib`, Transformer — `app/model/wardrobe_selector.pt`. Последний файл отсутствует в main: веса нужно предоставить отдельно. В `app/dvc.yaml` описан этап подготовки данных, а `app/pipeline.py` логирует параметры, метрики подготовки и артефакты в MLflow. Это не настроенное S3-хранилище и не автоматическая загрузка моделей из MLflow.
- **Обоснование:** 
  Локальные пути соответствуют текущему коду загрузки. DVC и MLflow помогают учитывать подготовку данных; общий MinIO/S3 и полный автоматизированный цикл версионирования моделей остаются вариантом развития, а не действующей инфраструктурой.
- **Последствия:**
    **Преимущества:** учёт артефактов подготовки данных; воспроизводимость и откат моделей требуют сохранения соответствующих весов и окружения.
    **Риски:** локальные артефакты нужно обеспечить отдельно на каждом окружении; без весов Transformer подбор возвращает 503. 

  ### ADR-03: Архитектурный стиль сервиса (Модульный монолит vs Микросервисы)

- **Статус:** Принято (Accepted)
- **Контекст:** 
  Сервис «Умный гардероб» включает несколько логических модулей: API, валидацию, предобработку, инференс, бизнес-логику, работу с БД, мониторинг. Возникает вопрос: разворачивать ли каждый модуль как отдельный микросервис или собрать всё в одно приложение?
- **Рассмотренные альтернативы:**
    **Микросервисная архитектура** — каждый модуль отдельный контейнер, общаются по HTTP.
    **Модульный монолит** — все модули в одном Python-приложении, но разделены по пакетам.
- **Решение:** 
  Выбран модульный монолит.
- **Обоснование:** 
  Для текущего учебного проекта выбран единый backend; отдельный Streamlit-клиент обращается к нему по HTTP. Микросервисы добавили бы избыточные сетевые задержки, усложнили бы локальную отладку, потребовали бы отдельной инфраструктуры. Модульный монолит позволяет быстро выполнять итерации, легко тестируется.
- **Последствия:**
   **Преимущества:** простота разработки, низкие задержки, простота отладки ошибок.
   **Риски:** При росте проекта увеличатся нагрузка на монолит и сложность его развития. Возможны конфликты при параллельной разработке разных модулей.

### Информационная безопасность
- **Аутентификация:** `app/security.py` сравнивает Bearer-токен с `APP_DEMO_TOKEN`. Неверный/отсутствующий токен — 401, не настроенный серверный токен — 503. Все допущенные запросы используют demo-`client_id="scada_demo"`; токен не связывается с `user_id` и правами на конкретный гардероб.
- **Защита от DoS:** `app/limiter.py` ограничивает три POST-маршрута суммарно до 60 запросов за скользящие 60 секунд на `client_id` в памяти одного процесса; превышение — 429 с `Retry-After`. Лимит общий для demo-клиентов, не по IP и не распределён между workers. Ограничение payload 2 МБ и серверный тайм-аут 5 секунд не реализованы. Тайм-ауты HTTP-клиента Streamlit не являются серверным ограничением.
- **152-ФЗ и приватность:** принудительный HTTPS в приложении не настроен; для него нужна внешняя настройка. `user_id` хранится без хэширования, в логах есть `image_path`; отсутствие персональных данных и соответствие 152-ФЗ не подтверждены. HTTPS и анонимизация остаются целевыми требованиями.

### Наблюдаемость и аудит
- **Логи:** `app/logger.py` пишет JSON в stdout. Основной API логирует события запуска/ошибок и событие CNN `inference` с `trace_id`, `image_path`, `source`, `latency_ms`; единый аудит каждого HTTP-запроса не реализован. Иллюстративная запись:
  ```json
  {"timestamp": "...", "level": "INFO", "logger": "wardrobe_api", "message": "inference", "trace_id": "...", "image_path": "tests/test_image1.jpg", "source": "ml_model", "latency_ms": 12.4}
  ```
- **Метрики:** Prometheus/Grafana, экспорт `/metrics` и scrape interval не реализованы. Следующие метрики — планируемые:
  - `http_requests_total` — счётчик по кодам ответа.
  - `http_request_duration_seconds` — гистограмма задержек.
  - `model_inference_duration_seconds` — время инференса.
  MLflow в пайплайне учитывает подготовку данных, а не эксплуатационные HTTP-метрики.
- **Дрейф данных:** еженедельная проверка и переобучение при снижении качества — целевой процесс; автоматические проверки и расписание отсутствуют.

### Устойчивость

- **Graceful degradation:** при не загруженной CNN `/api/v1/predict` возвращает 503 из зависимости `get_service`, до резервного правила. Ошибка обработки изображения — 400. Другие ошибки уже загруженного CNN-сервиса при текущем `USE_FALLBACK_ON_LOAD_ERROR=True` дают резервный ответ 200 с `confidence=null` и флагом проверки. Не загруженный Transformer — 503 для `/api/v1/outfit`; автоматического оператора нет.
- **Health-check:** `GET /health` и `GET /ready` проверяют CNN, а не готовность всех компонентов. `/health` возвращает 200 даже при `degraded`.
- **Бэкап:** целевое требование — резервировать `wardrobe.db`, `app/model/` и `app/artifacts/`; автоматический бэкап и восстановление не реализованы.
- **Проверки и Docker:** `.github/workflows/ml-ci-cd.yml` запускает только `tests/test_api.py` и `tests/test_cnn.py`, собирает образ и проверяет HTTP-успех `/health`. Это не проверка полного набора тестов, новых API-контрактов или работоспособности подбора. Существующий `dockerfile` запускает старый `app.app:app`; ограничения контейнера описаны в Scope.
