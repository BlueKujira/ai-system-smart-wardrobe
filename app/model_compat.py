"""Read a newer Keras archive using the pinned runtime without altering its weights.

Only explicitly null, optional configuration fields introduced after Keras 3.12
are omitted. Non-null values are preserved and must be supported by the runtime.
The original archive is never overwritten.
"""
import json
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def normalize_config(value):
    changed = 0
    if isinstance(value, dict):
        config = value.get("config")
        if isinstance(config, dict):
            fields = ()
            if value.get("class_name") == "GlorotUniform":
                fields = ("input_axes", "output_axes")
            elif value.get("class_name") == "Dense":
                fields = ("quantization_config",)
            for field in fields:
                if field in config and config[field] is None:
                    del config[field]
                    changed += 1
        for item in value.values():
            changed += normalize_config(item)
    elif isinstance(value, list):
        for item in value:
            changed += normalize_config(item)
    return changed


def load_model(path):
    import tensorflow as tf
    with ZipFile(path) as archive:
        config = json.loads(archive.read("config.json"))
        changed = normalize_config(config)
        if not changed:
            return tf.keras.models.load_model(path, compile=False)
        with tempfile.TemporaryDirectory(prefix="wardrobe-model-") as folder:
            compatible = Path(folder) / "compatible.keras"
            with ZipFile(compatible, "w", compression=ZIP_DEFLATED) as output:
                for name in archive.namelist():
                    data = json.dumps(config).encode() if name == "config.json" else archive.read(name)
                    output.writestr(name, data)
            return tf.keras.models.load_model(compatible, compile=False)
