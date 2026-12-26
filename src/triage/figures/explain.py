"""Looking inside the model (plan 7.2, Task 14B).

- `grad_cam`: Grad-CAM for the fine-tuned EfficientNet-B3. The gradient of one output with respect to the last
  feature map gives a weight per channel; the weighted sum, after ReLU, is the map.
- `attention_map`: the CLS token's attention to the patch tokens in the last DINOv2 block, averaged over heads.
- `SeedScoreHead`: the frozen cancer score (scaler, then each seed's logistic regression, averaged over seeds) as a
  torch module, so the gradient is of the score itself.

Both maps are returned in the frame of the tensor the model actually saw: `preprocess` is the repository's own
transform (features.build_preprocess), which takes the centre crop, resizes and takes a square centre crop. The map
has the tensor's height and width. Show it next to `model_view(x, ...)`, which is that same tensor turned back into
pixels, so the map and its picture cannot disagree. Maps are scaled to [0, 1]; an all-zero map stays zero.

A map shows where the model looked. It is not evidence for the score, and figures must not describe it as one.
"""
from __future__ import annotations

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


def _to_input_frame(grid: np.ndarray, size_hw: tuple[int, int]) -> np.ndarray:
    """Resize a small non-negative grid to the model input's height and width, then scale it to [0, 1]."""
    if not np.all(np.isfinite(grid)):
        raise ValueError("the map has non-finite values")
    t = torch.as_tensor(np.asarray(grid, dtype=np.float32))[None, None]
    up = F.interpolate(t, size=size_hw, mode="bilinear", align_corners=False)[0, 0].clamp_min(0.0)
    peak = float(up.max()) if up.numel() else 0.0
    if not peak > 0.0:
        return np.zeros(size_hw, dtype=np.float64)
    return (up / peak).numpy().astype(np.float64)


def grad_cam(model, image, *, preprocess, target: int) -> np.ndarray:
    """Grad-CAM map (model input frame, [0, 1]) for output `target` of `model`.

    The model needs `forward_features(x)` (a feature map (1, C, h, w)) and `forward_head(features)` (the outputs, one
    row per image). The gradient is taken with respect to a detached copy of the feature map, so it works whether or
    not the weights are frozen, and no backward hook is needed. `target` is required: pass the index of the cancer
    output. The map is of the model's own input, so show it with `model_view(x, mean, std)`.
    """
    x = preprocess(image).unsqueeze(0)
    model.eval()
    with torch.enable_grad():
        feats = model.forward_features(x).detach().requires_grad_(True)
        out = model.forward_head(feats).reshape(1, -1)
        if not 0 <= target < out.shape[1]:
            raise ValueError(f"target {target} is outside the model's {out.shape[1]} outputs")
        (grad,) = torch.autograd.grad(out[0, target], feats)
    weights = grad.mean(dim=(2, 3), keepdim=True)
    cam = F.relu((weights * feats.detach()).sum(dim=1))[0].numpy()
    return _to_input_frame(cam, (int(x.shape[-2]), int(x.shape[-1])))


def _patch_size(model) -> int:
    size = getattr(getattr(model, "patch_embed", None), "patch_size", None)
    if size is None:
        raise ValueError("the model needs patch_embed.patch_size to map attention to patches")
    return int(size[0] if isinstance(size, (tuple, list)) else size)


def attention_map(model, image, *, preprocess) -> np.ndarray:
    """CLS-to-patch attention of the last block (model input frame, [0, 1]).

    The model needs `blocks[-1].attn` with `qkv` (a Linear layer) and `num_heads`, and `forward_features(x)`. The
    attention is recomputed from the captured qkv output, so the pinned checkout needs no extra method. This is
    attention, not a cause: captions must say so.
    """
    model.eval()  # review-14 final review, ruling 14: as grad_cam does, so dropout cannot change the map
    x = preprocess(image).unsqueeze(0)
    attn = model.blocks[-1].attn
    captured: list[torch.Tensor] = []
    handle = attn.qkv.register_forward_hook(lambda _m, _i, out: captured.append(out.detach()))
    try:
        with torch.no_grad():
            model.forward_features(x)
    finally:
        handle.remove()
    if len(captured) != 1:
        raise RuntimeError(f"expected one call to the last block's qkv, saw {len(captured)}")
    qkv = captured[0]  # (1, N, 3C)
    batch, n_tokens, three_c = qkv.shape
    heads = int(attn.num_heads)
    dim = three_c // 3 // heads
    q, k, _ = qkv.reshape(batch, n_tokens, 3, heads, dim).unbind(2)
    q = q.permute(0, 2, 1, 3)
    k = k.permute(0, 2, 1, 3)
    weights = torch.softmax(q @ k.transpose(-1, -2) / dim ** 0.5, dim=-1)  # (1, heads, N, N)
    skip = 1 + int(getattr(model, "num_register_tokens", 0))  # CLS, then any register tokens
    ps = _patch_size(model)
    gh, gw = int(x.shape[-2]) // ps, int(x.shape[-1]) // ps
    if n_tokens - skip != gh * gw:
        raise ValueError(
            f"patch tokens ({n_tokens - skip}) do not match the {gh} x {gw} grid; check the register tokens"
        )
    cls_to_patch = weights[0, :, 0, skip:].mean(dim=0)
    return _to_input_frame(cls_to_patch.reshape(gh, gw).numpy(), (int(x.shape[-2]), int(x.shape[-1])))


def model_view(x: torch.Tensor, mean, std) -> np.ndarray:
    """The image the model actually saw, undone from its tensor (uint8, H x W x 3).

    Built from the preprocessed tensor itself, so a map and its picture come from the same pixels.
    """
    if x.dim() != 4 or x.shape[0] != 1:
        raise ValueError("model_view takes one image, shape (1, 3, H, W)")
    m = np.asarray(mean, dtype=np.float64)[:, None, None]
    s = np.asarray(std, dtype=np.float64)[:, None, None]
    arr = x[0].detach().cpu().numpy().astype(np.float64) * s + m
    arr = np.clip(np.round(arr * 255.0), 0, 255).astype(np.uint8)
    return np.transpose(arr, (1, 2, 0))


class SeedScoreHead(nn.Module):
    """The frozen cancer score as one torch module (the score of heads.py, Task 12).

    The score is the mean over seeds of sigmoid(((x - mean) / scale) . coef + intercept), with one (coef, intercept)
    row per seed. `pooled` is (B, D) and the output is (B, 1). Built from the arrays of a fitted Heads object, so
    Grad-CAM of this module is the gradient of the score itself.
    """

    def __init__(self, mean, scale, coef, intercept) -> None:
        super().__init__()
        self.register_buffer("mean", torch.as_tensor(np.asarray(mean, dtype=np.float32)))
        self.register_buffer("scale", torch.as_tensor(np.asarray(scale, dtype=np.float32)))
        self.register_buffer("coef", torch.as_tensor(np.asarray(coef, dtype=np.float32)))  # (S, D)
        self.register_buffer("intercept", torch.as_tensor(np.asarray(intercept, dtype=np.float32)))  # (S,)

    def forward(self, pooled: torch.Tensor) -> torch.Tensor:
        z = (pooled - self.mean) / self.scale
        logits = z @ self.coef.T + self.intercept
        return torch.sigmoid(logits).mean(dim=1, keepdim=True)
