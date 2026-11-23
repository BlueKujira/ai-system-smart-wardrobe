from app.model_compat import normalize_config


def test_only_known_null_fields_are_omitted():
    config = [
        {"class_name": "GlorotUniform", "config": {"seed": 42, "input_axes": None, "output_axes": None}},
        {"class_name": "Dense", "config": {"units": 5, "quantization_config": None}},
        {"class_name": "Dense", "config": {"units": 7, "quantization_config": {"mode": "int8"}}},
        {"class_name": "GlorotUniform", "config": {"input_axes": [1]}},
    ]
    assert normalize_config(config) == 3
    assert config[0]["config"] == {"seed": 42}
    assert config[1]["config"] == {"units": 5}
    assert config[2]["config"]["quantization_config"] == {"mode": "int8"}
    assert config[3]["config"]["input_axes"] == [1]
    assert normalize_config(config) == 0
