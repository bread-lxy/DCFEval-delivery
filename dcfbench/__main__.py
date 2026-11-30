"""Calculate a specified DCF model and write a new JSON result."""
import argparse
import json
from pathlib import Path

from .model import json_value, read_model, value_model

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("model", type=Path)
parser.add_argument("--output", required=True, type=Path)
args = parser.parse_args()
result = value_model(read_model(args.model))
with args.output.open("x", encoding="utf-8") as stream:
    json.dump(result, stream, default=json_value, ensure_ascii=False, indent=2)
    stream.write("\n")
