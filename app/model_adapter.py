from .service import CNNService
from .schemas import CNNRequest

class ModelAdapter:
    def __init__(self, model_path: str, mappings_path: str, preprocessor_path: str):
        self.service = CNNService(model_path, mappings_path, preprocessor_path)
        self.version = self.service.model.version

    def predict(self, req: CNNRequest):
        return self.service.predict(req)