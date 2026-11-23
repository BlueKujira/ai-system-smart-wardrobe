import sys
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from response_validation import ApiResponse, CNNAttributes, Metadata


ATTRIBUTE_LIMITS = [
    ("gender", 4), ("masterCategory", 6), ("subCategory", 44),
    ("articleType", 140), ("baseColour", 45), ("season", 3),
    ("usage", 7), ("weather", 3),
]


@pytest.fixture
def attributes():
    return {name: 0 for name, _ in ATTRIBUTE_LIMITS}


@pytest.fixture
def metadata():
    return {
        "model_version": "v1", "latency_ms": 12.5,
        "timestamp_utc": "2026-01-01T12:00:00Z",
        "source": "ml_model", "degraded": False,
    }


@pytest.fixture
def body(attributes, metadata):
    return {
        "trace_id": "c0b43113-d380-4e98-9146-77574ae6bfc1",
        "source": "ml_model", "attributes": attributes,
        "model_version": "v1", "needs_human_review": False,
        "confidence": 0.85, "metadata": metadata,
    }


@pytest.fixture
def fallback(body):
    body.update(source="fallback_rule", needs_human_review=True,
                confidence=None, attributes=None)
    body["metadata"].update(source="fallback_rule", degraded=True)
    return body


def test_model_response_parses_nested_types(body):
    result = ApiResponse.model_validate(body)

    assert result.trace_id == UUID(body["trace_id"])
    assert isinstance(result.attributes, CNNAttributes)
    assert isinstance(result.metadata, Metadata)
    assert isinstance(result.metadata.timestamp_utc, datetime)
    assert result.metadata.timestamp_utc.utcoffset() == timedelta(0)
    assert result.model_version == "v1"
    assert result.confidence == 0.85
    assert result.needs_human_review is False


@pytest.mark.parametrize("name,maximum", ATTRIBUTE_LIMITS)
@pytest.mark.parametrize("boundary", ["minimum", "maximum"])
def test_attribute_bounds_are_inclusive(attributes, name, maximum, boundary):
    value = 0 if boundary == "minimum" else maximum
    attributes[name] = value

    assert getattr(CNNAttributes.model_validate(attributes), name) == value


@pytest.mark.parametrize("name,maximum", ATTRIBUTE_LIMITS)
@pytest.mark.parametrize("boundary", ["below", "above"])
def test_out_of_range_attributes_are_rejected(attributes, name, maximum, boundary):
    attributes[name] = -1 if boundary == "below" else maximum + 1

    with pytest.raises(ValidationError) as caught:
        CNNAttributes.model_validate(attributes)

    assert (name,) in [error["loc"] for error in caught.value.errors()]


@pytest.mark.parametrize("name,maximum", ATTRIBUTE_LIMITS)
@pytest.mark.parametrize("invalid", [None, "invalid", 1.5, float("nan"),
                                     float("inf"), float("-inf")])
def test_invalid_attribute_values_are_rejected(attributes, name, maximum, invalid):
    attributes[name] = invalid

    with pytest.raises(ValidationError):
        CNNAttributes.model_validate(attributes)


@pytest.mark.parametrize("name,maximum", ATTRIBUTE_LIMITS)
def test_each_attribute_is_required(attributes, name, maximum):
    del attributes[name]

    with pytest.raises(ValidationError) as caught:
        CNNAttributes.model_validate(attributes)

    assert (name,) in [error["loc"] for error in caught.value.errors()]


@pytest.mark.parametrize("latency", [0, 0.5, 10000])
def test_nonnegative_latency_is_valid(metadata, latency):
    metadata["latency_ms"] = latency

    assert Metadata.model_validate(metadata).latency_ms == latency


@pytest.mark.parametrize("field,value", [
    ("model_version", ""), ("model_version", None),
    ("latency_ms", -0.01), ("latency_ms", float("nan")),
    ("latency_ms", float("inf")), ("latency_ms", float("-inf")),
    ("latency_ms", None), ("timestamp_utc", "not-a-date"),
    ("timestamp_utc", None), ("source", "unknown"),
    ("source", None), ("degraded", None), ("degraded", "unknown"),
])
def test_invalid_metadata_fields_are_rejected(metadata, field, value):
    metadata[field] = value

    with pytest.raises(ValidationError) as caught:
        Metadata.model_validate(metadata)

    assert (field,) in [error["loc"] for error in caught.value.errors()]


@pytest.mark.parametrize("field", ["model_version", "latency_ms", "timestamp_utc",
                                   "source", "degraded"])
def test_metadata_fields_are_required(metadata, field):
    del metadata[field]

    with pytest.raises(ValidationError) as caught:
        Metadata.model_validate(metadata)

    assert (field,) in [error["loc"] for error in caught.value.errors()]


@pytest.mark.parametrize("field", ["trace_id", "source", "model_version",
                                   "needs_human_review", "metadata"])
def test_response_required_fields(body, field):
    del body[field]

    with pytest.raises(ValidationError) as caught:
        ApiResponse.model_validate(body)

    assert (field,) in [error["loc"] for error in caught.value.errors()]


@pytest.mark.parametrize("confidence", [0.0, 0.5, 1.0])
def test_confidence_bounds_are_inclusive(body, confidence):
    body["confidence"] = confidence

    assert ApiResponse.model_validate(body).confidence == confidence


@pytest.mark.parametrize("confidence", [-0.01, 1.01, float("nan"),
                                        float("inf"), float("-inf"), "invalid"])
def test_invalid_confidence_is_rejected(body, confidence):
    body["confidence"] = confidence

    with pytest.raises(ValidationError):
        ApiResponse.model_validate(body)


@pytest.mark.parametrize("omit", [False, True])
def test_model_requires_confidence(body, omit):
    if omit:
        del body["confidence"]
    else:
        body["confidence"] = None

    with pytest.raises(ValidationError, match="Несогласованный результат модели"):
        ApiResponse.model_validate(body)


def test_model_cannot_be_degraded(body):
    body["metadata"]["degraded"] = True

    with pytest.raises(ValidationError, match="Несогласованный результат модели"):
        ApiResponse.model_validate(body)


@pytest.mark.parametrize("review", [False, True])
def test_model_allows_either_review_flag(body, review):
    body["needs_human_review"] = review

    assert ApiResponse.model_validate(body).needs_human_review is review


@pytest.mark.parametrize("omit_confidence", [False, True])
def test_valid_fallback_has_no_confidence(fallback, omit_confidence):
    if omit_confidence:
        del fallback["confidence"]

    result = ApiResponse.model_validate(fallback)

    assert result.metadata.source == "fallback_rule"
    assert result.metadata.degraded is True
    assert result.needs_human_review is True
    assert result.confidence is None


@pytest.mark.parametrize("degraded,review", [(False, True), (True, False),
                                           (False, False)])
def test_fallback_requires_degradation_and_review(fallback, degraded, review):
    fallback["metadata"]["degraded"] = degraded
    fallback["needs_human_review"] = review

    with pytest.raises(ValidationError, match="Несогласованный резервный режим"):
        ApiResponse.model_validate(fallback)


@pytest.mark.parametrize("confidence", [0.0, 0.5, 1.0])
def test_fallback_rejects_even_in_range_confidence(fallback, confidence):
    fallback["confidence"] = confidence

    with pytest.raises(ValidationError, match="Резервный контракт не выдает вероятность"):
        ApiResponse.model_validate(fallback)


@pytest.mark.parametrize("timestamp", ["2026-01-01T12:00:00Z",
                                      "2026-01-01T17:00:00+05:00"])
def test_aware_timestamps_are_accepted(body, timestamp):
    body["metadata"]["timestamp_utc"] = timestamp

    assert ApiResponse.model_validate(body).metadata.timestamp_utc.tzinfo is not None


@pytest.mark.parametrize("mode", ["ml_model", "fallback_rule"])
def test_naive_timestamp_is_rejected_in_both_modes(body, mode):
    body["metadata"].update(source=mode, degraded=mode == "fallback_rule",
                            timestamp_utc="2026-01-01T12:00:00")
    body.update(source=mode, needs_human_review=mode == "fallback_rule",
                confidence=None if mode == "fallback_rule" else 0.85)

    with pytest.raises(ValidationError, match="Время должно содержать часовой пояс"):
        ApiResponse.model_validate(body)


@pytest.mark.parametrize("omit", [False, True])
def test_attributes_are_optional(body, omit):
    if omit:
        del body["attributes"]
    else:
        body["attributes"] = None

    assert ApiResponse.model_validate(body).attributes is None


def test_nested_invalid_attribute_is_rejected(body):
    body["attributes"]["gender"] = 5

    with pytest.raises(ValidationError) as caught:
        ApiResponse.model_validate(body)

    assert ("attributes", "gender") in [e["loc"] for e in caught.value.errors()]


@pytest.mark.parametrize("trace_id", ["not-a-uuid", "", None])
def test_invalid_trace_id_is_rejected(body, trace_id):
    body["trace_id"] = trace_id

    with pytest.raises(ValidationError) as caught:
        ApiResponse.model_validate(body)

    assert ("trace_id",) in [e["loc"] for e in caught.value.errors()]


def test_valid_response_survives_json_round_trip(body):
    result = ApiResponse.model_validate(body)

    assert ApiResponse.model_validate_json(result.model_dump_json()) == result
