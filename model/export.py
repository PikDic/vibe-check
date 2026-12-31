"""Trained checkpoint -> small ONNX file the app loads. Usage: python model/export.py OUT_DIR DEST_DIR"""

import json
import pathlib
import shutil
import sys

import torch
from onnxruntime.quantization import QuantType, quantize_dynamic
from transformers import AutoConfig, AutoModel

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from train import Vibe

src, dst = map(pathlib.Path, sys.argv[1:3])
dst.mkdir(parents=True, exist_ok=True)


def load(d):
    c = json.loads((d / "config.json").read_text())
    m = Vibe(
        AutoModel.from_config(
            AutoConfig.for_model(c.pop("model_type"), **c), add_pooling_layer=False, attn_implementation="eager"
        )
    )
    m.load_state_dict(torch.load(d / "model.pt", weights_only=True), strict=False)  # older checkpoints lack "serious"
    return m.eval()


if __name__ == "__main__":
    m = load(src)
    x = torch.ones(2, 9, dtype=torch.long)
    torch.onnx.export(
        m,
        (x, x),
        str(dst / "f.onnx"),
        input_names=["input_ids", "attention_mask"],
        output_names=["scores", "serious"],
        dynamic_axes={
            "input_ids": {0: "b", 1: "t"},
            "attention_mask": {0: "b", 1: "t"},
            "scores": {0: "b"},
            "serious": {0: "b"},
        },
        opset_version=17,
        dynamo=False,
    )
    quantize_dynamic(str(dst / "f.onnx"), str(dst / "model.onnx"), weight_type=QuantType.QInt8, per_channel=True)
    (dst / "f.onnx").unlink()
    shutil.copy(src / "tokenizer.json", dst)
    print(round((dst / "model.onnx").stat().st_size / 1e6), "MB")
