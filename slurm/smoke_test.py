"""GPU smoke test for ~/envs/triage. Exits non-zero if any check fails.

Checks:
  T3.1  torch.cuda.is_available() is True
  T3.2  torch.__file__ starts with /opt/ohpc/ (cluster PyTorch survived)
  T3.3  timm efficientnet_b3 (pretrained=False) forward and backward on GPU
  OPS   torchvision.ops.nms runs on GPU
  T3.4  ~/envs/triage has fewer than 30,000 files
"""
import os
import subprocess
import sys
import traceback

import torch
import torchvision

results = {}


def check(name, fn):
    try:
        ok, detail = fn()
    except Exception:  # record the failure and keep going
        ok, detail = False, "exception:\n" + traceback.format_exc()
    results[name] = ok
    print(f"{name} {'PASS' if ok else 'FAIL'} {detail}", flush=True)


def t31():
    avail = torch.cuda.is_available()
    name = torch.cuda.get_device_name(0) if avail else "none"
    return avail, f"cuda_available={avail} device={name} torch={torch.__version__}"


def t32():
    path = torch.__file__
    return path.startswith("/opt/ohpc/"), f"torch.__file__={path}"


def t33():
    import timm

    model = timm.create_model("efficientnet_b3", pretrained=False, num_classes=2).cuda().train()
    x = torch.randn(4, 3, 224, 224, device="cuda")
    out = model(x)
    out.float().sum().backward()
    torch.cuda.synchronize()
    grads_ok = all(p.grad is None or torch.isfinite(p.grad).all().item() for p in model.parameters())
    shape_ok = tuple(out.shape) == (4, 2)
    ok = shape_ok and grads_ok
    return ok, f"timm={timm.__version__} out_shape={tuple(out.shape)} grads_finite={grads_ok}"


def ops_nms():
    from torchvision.ops import nms

    boxes = torch.tensor(
        [[0, 0, 10, 10], [1, 1, 10, 10], [20, 20, 30, 30]], dtype=torch.float32, device="cuda"
    )
    scores = torch.tensor([0.9, 0.8, 0.7], device="cuda")
    keep = nms(boxes, scores, 0.5).tolist()
    ok = keep == [0, 2] and boxes.is_cuda
    return ok, f"torchvision={torchvision.__version__} nms_keep={keep} on_cuda={boxes.is_cuda}"


def t34():
    env_dir = os.path.expanduser("~/envs/triage")
    out = subprocess.run(f"find '{env_dir}' | wc -l", shell=True, capture_output=True, text=True)
    count = int(out.stdout.strip())
    return count < 30000, f"file_count={count} limit=30000 dir={env_dir}"


if __name__ == "__main__":
    check("T3.1", t31)
    check("T3.2", t32)
    check("T3.3", t33)
    check("OPS_NMS_GPU", ops_nms)
    check("T3.4", t34)
    failed = [k for k, v in results.items() if not v]
    print(f"SUMMARY passed={len(results) - len(failed)} failed={len(failed)} failed_checks={failed}")
    sys.exit(1 if failed else 0)
