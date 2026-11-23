import joblib
from app.inference import CNNModel
from app.preprocessing import load_and_preprocess
from app.schemas import CNNAttributes, CNNRequest, ModelPrediction

CONFIDENCE_T = 0.50
SEASON_TO_WEATHER = {0: 0, 1: 1, 2: 2, 3: 3}

class CNNService:
    def __init__(self, model_path, mappings_path, preprocessor_path):
        self.model = CNNModel(model_path, mappings_path)
        self.preprocessor = joblib.load(preprocessor_path)
        if self.preprocessor.get("mappings") != self.model.mappings:
            raise ValueError("Model and preprocessor mappings do not match")
        if self.preprocessor.get("image_size") != self.model.image_size:
            raise ValueError("Model and preprocessor image sizes do not match")

    @property
    def version(self):
        return self.model.version

    def labels(self, attributes):
        result = {}
        for name, idx in attributes.model_dump().items():
            if name == "weather":
                result[name] = ["Cloudy", "Rainy", "Sunny", "Snowy"][idx]
            else:
                reverse = {value: key for key, value in self.model.mappings[name].items()}
                result[name] = reverse[idx]
        return result

    def predict(self, request: CNNRequest):
        img_array = load_and_preprocess(request.image_path, self.preprocessor["image_size"])
        attrs, confidence = self.model.predict_with_confidence(img_array)
        attrs["weather"] = SEASON_TO_WEATHER[attrs["season"]]
        return ModelPrediction(
            attributes=CNNAttributes(**attrs), confidence=confidence,
            model_version=self.model.version, needs_human_review=confidence < CONFIDENCE_T)
