import json
from pathlib import Path
from threading import Lock
import numpy as np
from app.model_compat import load_model
from app.schemas import ModelUnavailableError

class CNNModel:
    MODEL_VERSION = "1.0.0"

    def __init__(self, model_path, mappings_path):
        if not Path(model_path).is_file() or not Path(mappings_path).is_file():
            raise ModelUnavailableError("Модель или справочники не найдены")
        try:
            self.model = load_model(model_path)
            self.mappings = json.loads(Path(mappings_path).read_text(encoding="utf-8"))
            self.attributes = list(self.mappings)
            self.image_size = int(self.model.input_shape[1])
            for name, mapping in self.mappings.items():
                if set(mapping.values()) != set(range(len(mapping))):
                    raise ValueError("Non-contiguous class mapping")
                if self.model.get_layer(name).units != len(mapping):
                    raise ValueError("Output size does not match mapping")
            self.lock = Lock()
        except Exception as exc:
            raise ModelUnavailableError("Ошибка загрузки модели") from exc

    def predict_with_confidence(self, img_array):
        try:
            with self.lock:
                preds = self.model(img_array, training=False)
            attrs, confidences = {}, []
            for attr in self.attributes:
                probs = np.asarray(preds[attr])[0]
                if (probs.shape != (len(self.mappings[attr]),) or not np.isfinite(probs).all()
                    or np.any(probs < 0) or np.any(probs > 1)
                    or not np.isclose(probs.sum(), 1, atol=1e-3)):
                    raise ValueError("Invalid model output")
                idx = int(np.argmax(probs))
                attrs[attr] = idx
                confidences.append(float(probs[idx]))
            return attrs, float(np.mean(confidences))
        except Exception as exc:
            raise ModelUnavailableError("Ошибка предсказания") from exc

    def predict(self, img_array):
        return self.predict_with_confidence(img_array)[0]

    @property
    def version(self):
        return self.MODEL_VERSION
