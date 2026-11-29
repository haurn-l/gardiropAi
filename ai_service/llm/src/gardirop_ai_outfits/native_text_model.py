"""Native architecture from WangXin93/text-conditioned-outfit-recommendation.
Pinned source 91ed4fad653d44397fcf0bb4b8359b4a7d2c607c; MIT, copyright 2024 WangX.
See native_text_LICENSE.txt. Imported only by explicit model setup.
"""

import torch
from torch import nn


class ImageLinear(nn.Module):
    def __init__(self):
        super().__init__()
        self.img_fc = nn.Linear(512, 64)

    def forward(self, x):
        return self.img_fc(x)


class TextLinear(nn.Module):
    def __init__(self, out):
        super().__init__()
        self.sentence_fc = nn.Linear(512, out)

    def forward(self, x):
        return self.sentence_fc(x)


class NativeText(nn.Module):
    def __init__(self):
        super().__init__()
        self.img_encoder = ImageLinear()
        self.text_encoder = TextLinear(64)
        self.outfit_txt_encoder = TextLinear(128)
        self.outfit_token = nn.Parameter(torch.zeros(1, 128))
        layer = nn.TransformerDecoderLayer(d_model=128, nhead=16, batch_first=True, dropout=0.1)
        self.transformer_decoder = nn.TransformerDecoder(layer, num_layers=3)
        self.mlp = nn.Sequential(nn.Linear(128, 128), nn.ReLU(), nn.Linear(128, 1))

    def forward(self, images, item_text, query):
        emb = torch.cat([self.img_encoder(images), self.text_encoder(item_text)], dim=-1)
        memory = torch.cat([self.outfit_txt_encoder(query)[:, None], emb], dim=1)
        target = torch.cat([self.outfit_token.expand(images.shape[0], -1)[:, None], emb], dim=1)
        mask = torch.zeros(target.shape[:2], dtype=torch.bool, device=target.device)
        out = self.transformer_decoder(
            target, memory, tgt_key_padding_mask=mask, memory_key_padding_mask=mask
        )
        return self.mlp(out[:, 0]).flatten()
