from dataclasses import dataclass
from typing import Dict
import torch
from torch import nn
import torch.nn.functional as F

@dataclass
class WardrobeSelectorConfig:
    attributes: Dict[str, int] = None
    embedding_dim_per_attr: int = 16
    d_embed: int = 128
    dropout: float = 0.2
    n_head: int = 8
    d_ffn: int = 512
    n_layers: int = 4
    max_wardrobe_size: int = 50
    max_outfit_size: int = 5
    
    def __post_init__(self):
        if self.attributes is None:
            self.attributes = {
                'gender': 5,
                'masterCategory': 7,
                'subCategory': 45,
                'articleType': 143,
                'baseColour': 46,
                'season': 4,
                'usage': 9,
                'weather': 4,
            }

class SingleAttributeEncoder(nn.Module):
    def __init__(self, num_classes: int, embedding_dim: int = 16):
        super().__init__()
        self.embedding = nn.Embedding(num_classes, embedding_dim)
        nn.init.normal_(self.embedding.weight, mean=0, std=0.02)
    
    def forward(self, indices):
        return self.embedding(indices)

class MultiAttributeEncoder(nn.Module):
    def __init__(self, attributes, embedding_dim_per_attr=16, d_embed=128, dropout=0.2):
        super().__init__()
        self.attr_names = list(attributes.keys())
        self.encoders = nn.ModuleDict({
            name: SingleAttributeEncoder(n, embedding_dim_per_attr)
            for name, n in attributes.items()
        })
        total_dim = embedding_dim_per_attr * len(attributes)
        self.proj = nn.Sequential(
            nn.Linear(total_dim, d_embed),
            nn.LayerNorm(d_embed),
            nn.Dropout(dropout),
        )
    
    def forward(self, attrs):
        embeddings = [self.encoders[name](attrs[name]) for name in self.attr_names]
        concat = torch.cat(embeddings, dim=-1)
        return self.proj(concat)

class WardrobeSelector(nn.Module):
    def __init__(self, cfg: WardrobeSelectorConfig):
        super().__init__()
        self.cfg = cfg
    
        self.item_enc = MultiAttributeEncoder(
            attributes=cfg.attributes,
            embedding_dim_per_attr=cfg.embedding_dim_per_attr,
            d_embed=cfg.d_embed,
            dropout=cfg.dropout,
        )
        
        layer = nn.TransformerEncoderLayer(
            d_model=cfg.d_embed,
            nhead=cfg.n_head,
            dim_feedforward=cfg.d_ffn,
            dropout=cfg.dropout,
            batch_first=True,
            norm_first=True,
            activation=F.mish,
        )
        self.wardrobe_encoder = nn.TransformerEncoder(layer, num_layers=cfg.n_layers)
        
        self.query_proj = nn.Sequential(
            nn.Linear(cfg.d_embed, cfg.d_embed),
            nn.LayerNorm(cfg.d_embed),
            nn.Dropout(cfg.dropout),
        )
        
        self.attention = nn.MultiheadAttention(
            embed_dim=cfg.d_embed,
            num_heads=cfg.n_head,
            dropout=cfg.dropout,
            batch_first=True,
        )
        
        self.slot_emb = nn.Parameter(torch.randn(cfg.max_outfit_size, cfg.d_embed) * 0.02)
        
        self.out_proj = nn.Linear(cfg.d_embed, cfg.d_embed, bias=False)
    
    @property
    def device(self):
        return next(self.parameters()).device
    
    def forward(self, query_attrs, wardrobe_attrs, wardrobe_mask=None):
        B = query_attrs['gender'].size(0)
        
        query_padded = {k: v.unsqueeze(1) for k, v in query_attrs.items()} 
        query_emb = self.item_enc(query_padded)  
        query_emb = self.query_proj(query_emb)    
        
        wardrobe_emb = self.item_enc(wardrobe_attrs) 
        wardrobe_emb = self.wardrobe_encoder(
            wardrobe_emb,
            src_key_padding_mask=wardrobe_mask,
        )  
    
        attn_out, attn_weights = self.attention(
            query_emb, wardrobe_emb, wardrobe_emb,
            key_padding_mask=wardrobe_mask,
        )   
        
        slot_embs = self.slot_emb.unsqueeze(0).expand(B, -1, -1)  
        
        attn_expanded = attn_out.expand(-1, self.cfg.max_outfit_size, -1)  
        combined = slot_embs + attn_expanded 
        combined_proj = self.out_proj(combined)  
        
        scores = torch.matmul(combined_proj, wardrobe_emb.transpose(-2, -1))

        scores = scores / (self.cfg.d_embed ** 0.5)
        
        return scores
    
    def select_outfit(self, query_attrs, wardrobe_attrs, wardrobe_mask=None, temperature=1.0):
        scores = self.forward(query_attrs, wardrobe_attrs, wardrobe_mask)
        
        if wardrobe_mask is not None:
            scores = scores.masked_fill(
                wardrobe_mask.unsqueeze(1), -1e9
            )
        
        probs = F.softmax(scores / temperature, dim=-1)
        
        selected = probs.argmax(dim=-1)  
        
        return selected, probs