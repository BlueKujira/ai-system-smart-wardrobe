import os
import sys
from typing import Dict, List
import torch
import app.wardrobe_selector
sys.modules['wardrobe_selector'] = app.wardrobe_selector
from app.wardrobe_selector import WardrobeSelector, WardrobeSelectorConfig
from app.schemas import OutfitServiceRequest, OutfitResult

ATTR_NAMES = ['gender', 'masterCategory', 'subCategory',
              'articleType', 'baseColour', 'season', 'usage', 'weather']

class OutfitService:
    MODEL_VERSION = "v1.0.0"

    def __init__(self, model_path: str, device: str = 'cpu'):
        if not os.path.exists(model_path):
            raise FileNotFoundError(f'Модель не найдена: {model_path}')

        checkpoint = torch.load(model_path, map_location=device, weights_only=False)
        
        cfg = checkpoint['cfg']
        if isinstance(cfg, dict):
            cfg = WardrobeSelectorConfig(**cfg)
            
        self.model = WardrobeSelector(cfg)
        self.model.load_state_dict(checkpoint['model_state'])
        self.model.eval()
        self.model.to(device)
        self.device = device
        print(f'Трансформер WardrobeSelector загружен на {device}')

    def select(self, req: OutfitServiceRequest):
        if len(req.wardrobe) == 0:
            raise ValueError('Гардероб пуст')
        if len(req.wardrobe) > self.model.cfg.max_wardrobe_size:
            raise ValueError(f'Гардероб превышает лимит ({self.model.cfg.max_wardrobe_size})')

        query_tensor = self.prepare_query(req.query_attrs)
        wardrobe_tensor = self.prepare_wardrobe(req.wardrobe)

        with torch.no_grad():
            selected, probs = self.model.select_outfit(
                query_tensor, wardrobe_tensor,
                wardrobe_mask=None,
            )

        indices = selected[0].tolist()
        seen = set()
        unique = []
        for idx in indices:
            if idx not in seen and idx < len(req.wardrobe):
                seen.add(idx)
                unique.append(idx)

        result_items = []
        for i, idx in enumerate(unique):
            item = req.wardrobe[idx].copy()
            item['score'] = float(probs[0, i, idx])
            result_items.append(item)

        return OutfitResult(
            items=result_items,
            model_version=self.MODEL_VERSION,
            needs_human_review=len(result_items) == 0
        )

    def prepare_query(self, query_attrs: Dict[str, int]):
        return {
            name: torch.tensor([query_attrs[name]], device=self.device)
            for name in ATTR_NAMES
        }

    def prepare_wardrobe(self, wardrobe: List[Dict]):
        return {
            name: torch.tensor([[item[name] for item in wardrobe]],device=self.device,)
            for name in ATTR_NAMES
        }