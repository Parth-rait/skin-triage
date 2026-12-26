"""Task 14B tests: looking inside the model (explain.py).

The preprocessing is the repository's own (features.build_preprocess), so the tests run the real centre crop,
resize and square centre crop. The right answer is known from the input: a white blob is placed on a black image,
and the blob's cell in the model's own input tensor is found from that tensor. The map must peak in that cell
(off-centre and off the diagonal, on a non-square image). A model that reads one cell is used where the answer
must be known exactly.
"""
from __future__ import annotations

import types

import numpy as np
import pytest
import torch
import torch.nn as nn
import torch.nn.functional as F
from PIL import Image

from triage.figures import explain
from triage.scoring.features import build_preprocess

GRID = 4  # CellModel reads a GRID x GRID grid of its input
CHANNELS = GRID * GRID
PATCH = 14
C_DIM = 2
IMG_H, IMG_W = 450, 600  # non-square, and the centre crop at 0.8 is 360 x 480


def _spec(size: int):
    """The fields build_preprocess reads from a ModelSpec (resize, crop, interpolation, mean, std).

    mean 0 and std 1 keep the background at 0 (not -1), so the cell features are not negative: ReLU in Grad-CAM would
    otherwise zero a map whose target cell is mostly background. The real normalisation is exercised by the
    model_view round trip below."""
    return types.SimpleNamespace(resize=size, crop=size, interpolation="bilinear",
                                 mean=(0.0, 0.0, 0.0), std=(1.0, 1.0, 1.0))


def _blob(centre_yx, size: int = 120) -> Image.Image:
    """A white square on black, centred at (y, x) in the original image."""
    arr = np.zeros((IMG_H, IMG_W, 3), dtype=np.uint8)
    y, x = centre_yx
    arr[y - size // 2: y + size // 2, x - size // 2: x + size // 2] = 255
    return Image.fromarray(arr)


def _blob_cell(pre_tensor: torch.Tensor, cell: int) -> tuple[int, int]:
    """The (row, col) of the blob's cell in the model input, from the tensor itself (channel 0, bright pixels).

    Accepts (C, H, W) or (1, C, H, W)."""
    t = pre_tensor[0] if pre_tensor.dim() == 4 else pre_tensor
    channel = t[0].numpy()
    bright = channel > 0.5 * channel.max()
    ys, xs = np.nonzero(bright)
    h, w = channel.shape
    return int(ys.mean() // (h / cell)), int(xs.mean() // (w / cell))


class CellModel(nn.Module):
    """Output is the mean brightness of one cell of a GRID x GRID grid of its input (timm-like API).

    forward_features returns a (B, CHANNELS, GRID, GRID) map. Channel c is non-zero only at cell c, so the output
    depends on one cell only, and Grad-CAM must point there.
    """

    def __init__(self, row: int, col: int, frozen: bool = False):
        super().__init__()
        self.row, self.col = row, col
        self.anchor = nn.Parameter(torch.zeros(1))  # keeps the features in the autograd graph, as real weights do
        if frozen:
            self.anchor.requires_grad_(False)

    def forward_features(self, x: torch.Tensor) -> torch.Tensor:
        pooled = F.adaptive_avg_pool2d(x.mean(dim=1, keepdim=True), GRID)  # (B,1,GRID,GRID)
        cell = torch.arange(CHANNELS).reshape(1, CHANNELS, 1, 1)
        index = (torch.arange(GRID).reshape(1, 1, GRID, 1) * GRID + torch.arange(GRID).reshape(1, 1, 1, GRID))
        mask = (cell == index).to(pooled.dtype)  # channel c lives only at cell c
        return pooled * mask + 0.0 * self.anchor

    def forward_head(self, feats: torch.Tensor) -> torch.Tensor:
        return feats[:, self.row * GRID + self.col, self.row, self.col].reshape(-1, 1)


def _peak_cell(cam: np.ndarray, cell: int) -> tuple[int, int]:
    r, c = np.unravel_index(int(np.argmax(cam)), cam.shape)
    h, w = cam.shape
    return int(r // (h / cell)), int(c // (w / cell))


# Grad-CAM -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("centre", [(225, 300), (150, 450), (300, 120)], ids=["centre", "top-right", "bottom-left"])
def test_grad_cam_peaks_in_the_cell_where_the_blob_is(centre):
    spec = _spec(64)
    pre = build_preprocess(spec, 0.8)
    image = _blob(centre)
    row, col = _blob_cell(pre(image).unsqueeze(0), GRID)
    cam = explain.grad_cam(CellModel(row, col), image, preprocess=pre, target=0)
    assert cam.shape == (64, 64)  # the model's input frame, not the image or the crop
    assert _peak_cell(cam, GRID) == (row, col)
    assert 0.0 <= cam.min() and cam.max() == pytest.approx(1.0)


def test_grad_cam_map_matches_model_view_in_the_same_frame():
    spec = _spec(64)
    pre = build_preprocess(spec, 0.8)
    image = _blob((150, 450))
    x = pre(image).unsqueeze(0)
    row, col = _blob_cell(x, GRID)
    cam = explain.grad_cam(CellModel(row, col), image, preprocess=pre, target=0)
    view = explain.model_view(x, spec.mean, spec.std)
    assert view.shape[:2] == cam.shape
    bright_rows, bright_cols = np.nonzero(view.max(axis=2) > 128)
    assert bright_rows.size > 0
    assert _peak_cell(cam, GRID) == (row, col)
    assert (int(bright_rows.mean() // (64 / GRID)), int(bright_cols.mean() // (64 / GRID))) == (row, col)


def test_grad_cam_works_with_frozen_weights():
    spec = _spec(64)
    pre = build_preprocess(spec, 0.8)
    image = _blob((300, 120))
    row, col = _blob_cell(pre(image).unsqueeze(0), GRID)
    cam = explain.grad_cam(CellModel(row, col, frozen=True), image, preprocess=pre, target=0)
    assert _peak_cell(cam, GRID) == (row, col)


def test_grad_cam_input_independent_model_gives_zeros_not_nan():
    class Constant(CellModel):
        def forward_features(self, x):  # the features ignore the image and are all zero
            return torch.zeros(x.shape[0], CHANNELS, GRID, GRID) + 0.0 * self.anchor

    pre = build_preprocess(_spec(64), 0.8)
    cam = explain.grad_cam(Constant(0, 0), _blob((225, 300)), preprocess=pre, target=0)
    assert np.all(np.isfinite(cam))
    assert float(cam.max()) == 0.0


def test_grad_cam_black_image_gives_zeros_not_nan():
    pre = build_preprocess(_spec(64), 0.8)
    black = Image.fromarray(np.zeros((IMG_H, IMG_W, 3), dtype=np.uint8))
    cam = explain.grad_cam(CellModel(0, 0), black, preprocess=pre, target=0)
    assert np.all(np.isfinite(cam)) and float(cam.max()) == 0.0


def test_grad_cam_target_is_required_and_checked():
    pre = build_preprocess(_spec(64), 0.8)
    with pytest.raises(TypeError):
        explain.grad_cam(CellModel(0, 0), _blob((225, 300)), preprocess=pre)  # no default target
    with pytest.raises(ValueError, match="outside"):
        explain.grad_cam(CellModel(0, 0), _blob((225, 300)), preprocess=pre, target=3)


# DINOv2-style attention -----------------------------------------------------------------------------

class _Attn(nn.Module):
    def __init__(self):
        super().__init__()
        self.num_heads = 1
        self.qkv = nn.Linear(C_DIM, 3 * C_DIM, bias=False)
        with torch.no_grad():
            self.qkv.weight.copy_(torch.cat([torch.eye(C_DIM)] * 3, dim=0))


class TinyViT(nn.Module):
    """Tokens: a CLS token and one token per patch of the input's grid. The CLS query matches the key of the patch
    named by `target` (a large first coordinate); every other token is zero. Attention from CLS concentrates on it."""

    def __init__(self, target: tuple[int, int], register: int = 0):
        super().__init__()
        self.patch_embed = types.SimpleNamespace(patch_size=(PATCH, PATCH))
        self.num_register_tokens = register
        self.blocks = nn.ModuleList([nn.Module()])
        self.blocks[-1].attn = _Attn()
        self.target = target

    def forward_features(self, x: torch.Tensor) -> torch.Tensor:
        gh, gw = x.shape[-2] // PATCH, x.shape[-1] // PATCH
        tokens = torch.zeros(x.shape[0], 1 + gh * gw, C_DIM)
        tokens[:, 0, 0] = 1.0  # CLS query
        for r in range(gh):
            for c in range(gw):
                tokens[:, 1 + r * gw + c, 0] = 5.0 if (r, c) == self.target else 0.0
        tokens = tokens + 0.0 * x.mean()  # keep the input in the graph
        self.blocks[-1].attn.qkv(tokens)
        return tokens


@pytest.mark.parametrize("centre", [(225, 300), (150, 450), (300, 120)], ids=["centre", "top-right", "bottom-left"])
def test_attention_map_peaks_at_the_patch_the_cls_token_attends_to(centre):
    spec = _spec(56)  # a 4 x 4 patch grid of 14 px
    pre = build_preprocess(spec, 0.8)
    image = _blob(centre)
    row, col = _blob_cell(pre(image).unsqueeze(0), 4)
    amap = explain.attention_map(TinyViT((row, col)), image, preprocess=pre)
    assert amap.shape == (56, 56)
    assert _peak_cell(amap, 4) == (row, col)


def test_attention_map_skips_register_tokens():
    pre = build_preprocess(_spec(56), 0.8)
    with pytest.raises(ValueError, match="patch"):
        explain.attention_map(TinyViT((0, 0), register=1), _blob((225, 300)), preprocess=pre)


# Model view and the cancer-score head -----------------------------------------------------------------

def test_model_view_undoes_normalisation_exactly():
    mean, std = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)
    rng = np.random.default_rng(0)
    arr = rng.integers(0, 256, size=(16, 24, 3), dtype=np.uint8)
    from torchvision import transforms
    tensor = transforms.Normalize(mean=list(mean), std=list(std))(transforms.ToTensor()(Image.fromarray(arr)))
    back = explain.model_view(tensor.unsqueeze(0), mean, std)
    assert back.dtype == np.uint8 and back.shape == (16, 24, 3)
    assert np.max(np.abs(back.astype(int) - arr.astype(int))) <= 1


def test_model_view_rejects_a_batch():
    with pytest.raises(ValueError, match="one image"):
        explain.model_view(torch.zeros(2, 3, 4, 4), (0, 0, 0), (1, 1, 1))


def test_seed_score_head_is_the_mean_of_the_seed_sigmoids():
    rng = np.random.default_rng(1)
    mean, scale = rng.normal(size=6), rng.uniform(0.5, 2.0, size=6)
    coef, intercept = rng.normal(size=(5, 6)), rng.normal(size=5)
    head = explain.SeedScoreHead(mean, scale, coef, intercept)
    pooled = rng.normal(size=(4, 6)).astype(np.float32)
    z = (pooled - mean) / scale
    want = (1 / (1 + np.exp(-(z @ coef.T + intercept)))).mean(axis=1, keepdims=True)
    got = head(torch.as_tensor(pooled)).detach().numpy()
    assert got.shape == (4, 1)
    assert np.allclose(got, want, atol=1e-5)


def test_grad_cam_through_the_score_head_has_a_gradient():
    class ScoreModel(CellModel):
        def __init__(self):
            super().__init__(0, 0)
            rng = np.random.default_rng(2)
            self.head = explain.SeedScoreHead(np.zeros(CHANNELS), np.ones(CHANNELS),
                                              rng.normal(size=(5, CHANNELS)), np.zeros(5))

        def forward_head(self, feats):
            return self.head(feats.mean(dim=(2, 3)))

    pre = build_preprocess(_spec(64), 0.8)
    cam = explain.grad_cam(ScoreModel(), _blob((225, 300)), preprocess=pre, target=0)
    assert cam.shape == (64, 64) and np.all(np.isfinite(cam))
