"""ONNX-safe native attention math. Original learned weights, post-norm and eval dropout."""

import torch
from torch.nn import functional as functional


class ExportableNative(torch.nn.Module):
    def __init__(self, original):
        super().__init__()
        self.original = original

    @staticmethod
    def attention(layer, query, key, value):
        wq, wk, wv = layer.in_proj_weight.chunk(3, dim=0)
        bq, bk, bv = layer.in_proj_bias.chunk(3, dim=0)
        q = functional.linear(query, wq, bq)
        k = functional.linear(key, wk, bk)
        v = functional.linear(value, wv, bv)
        heads = layer.num_heads
        dim = layer.embed_dim // heads
        q = q.reshape(q.shape[0], q.shape[1], heads, dim).transpose(1, 2)
        k = k.reshape(k.shape[0], k.shape[1], heads, dim).transpose(1, 2)
        v = v.reshape(v.shape[0], v.shape[1], heads, dim).transpose(1, 2)
        result = functional.scaled_dot_product_attention(q, k, v, dropout_p=0.0)
        result = result.transpose(1, 2).reshape(query.shape[0], query.shape[1], layer.embed_dim)
        return functional.linear(result, layer.out_proj.weight, layer.out_proj.bias)

    def forward(self, images, item_text, query):
        model = self.original
        emb = torch.cat([model.img_encoder(images), model.text_encoder(item_text)], dim=-1)
        memory = torch.cat([model.outfit_txt_encoder(query)[:, None], emb], dim=1)
        x = torch.cat([model.outfit_token.expand(images.shape[0], -1)[:, None], emb], dim=1)
        for layer in model.transformer_decoder.layers:
            x = layer.norm1(x + self.attention(layer.self_attn, x, x, x))
            x = layer.norm2(x + self.attention(layer.multihead_attn, x, memory, memory))
            x = layer.norm3(x + layer.linear2(functional.relu(layer.linear1(x))))
        return model.mlp(x[:, 0]).flatten()
