"""Deterministic orthogonal chart-axis calibration from explicit anchors."""
from __future__ import annotations
import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path


@dataclass(frozen=True)
class Axis:
    position0: float
    value0: float
    position1: float
    value1: float
    scale: str = "linear"

    def __post_init__(self):
        if not all(math.isfinite(x) for x in (self.position0, self.position1,
                                              self.value0, self.value1)):
            raise ValueError("non-finite anchor")
        if self.position0 == self.position1 or self.value0 == self.value1:
            raise ValueError("degenerate axis")
        if self.scale not in ("linear", "log10"):
            raise ValueError("unsupported scale")
        if self.scale == "log10" and min(self.value0, self.value1) <= 0:
            raise ValueError("log axis requires positive values")

    def value(self, position):
        if not math.isfinite(position) or not min(self.position0, self.position1) <= position <= max(self.position0, self.position1):
            raise ValueError("position outside calibrated interval")
        t = (position-self.position0)/(self.position1-self.position0)
        if self.scale == "linear":
            result = (1-t)*self.value0 + t*self.value1
        else:
            result = 10**((1-t)*math.log10(self.value0)+t*math.log10(self.value1))
        if not math.isfinite(result):
            raise ValueError("non-finite result")
        return result


def calibrate(document):
    if not isinstance(document.get("coordinate_space"), str) or not document["coordinate_space"]:
        raise ValueError("coordinate space is required")
    x, y = Axis(**document["x_axis"]), Axis(**document["y_axis"])
    series = []
    for item in document["series"]:
        series.append(dict(id=item["id"], points=[
            dict(source_position=[px, py], x=x.value(px), y=y.value(py))
            for px, py in item["points"]]))
    return dict(schema_version="0.1", status="calibrated_unreviewed",
                input=document, series=series,
                warnings=["Manual anchors and point positions; no detection.",
                          "Two anchors do not independently validate tick selection.",
                          "Digitized estimates are not original measurements."])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    data = calibrate(json.loads(a.input.read_text(encoding="utf-8")))
    with a.output.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main()
