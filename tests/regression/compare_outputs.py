"""Semantic comparison of two DICOM2SPHN output folders (a baseline and a new run), per patient.

- References ({"id": ...}) to items in the content are replaced by the item itself, so that linked concepts (such as the
  contrast agent administration events) are compared by their values, not by their generated ids.
- Ignores the generated ids, sourceConceptID and the extraction datetime, plus the properties given with --ignore.
- Lists are compared as multisets, frame lists (sphn:hasImagingFrame) as sets.
- --convert-2026-to-2027 converts the baseline from the structure of SPHN schema 2026.1 to the one of 2027.1 first:
  the event and phase of a CT/MR/X-ray frame become one ContrastAgentContext, and single active ingredients and PET
  radiopharmaceutical administration events become lists.

Prints the patients that differ, with a few items that are only in the baseline or only in the new output.
Exit code 0 if all patients are semantically identical, else 1.

Usage: python tests/regression/compare_outputs.py <baseline_dir> <new_dir> [--ignore sphn:hasStartDateTime ...] [--convert-2026-to-2027]
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ALWAYS_IGNORED = {"id", "sourceConceptID", "sphn:hasExtractionDateTime", "target_concept"}


def files_per_patient(folder: Path) -> dict[str, list[Path]]:
    """The output files per patient (a patient can have several files: -a, -b, ...)"""
    out = defaultdict(list)
    for f in sorted(folder.glob("*.json")):
        m = re.match(r"output_patient_(.+)_[0-9a-f]{32}(-[a-z])?$", f.stem)
        out[m.group(1) if m else f.stem].append(f)
    return out


def convert_2026_to_2027(o, key=None):
    """Converts the structure of SPHN schema 2026.1 to the one of 2027.1 (no change on 2027.1 data)"""
    if isinstance(o, list):
        return [convert_2026_to_2027(x, key) for x in o]
    if not isinstance(o, dict):
        return o
    d = {k: convert_2026_to_2027(v, k) for k, v in o.items()}
    if key != "sphn:hasContrastAgentContext":
        event, phase = d.pop("sphn:hasContrastAgentAdministrationEvent", None), d.pop("sphn:hasContrastAgentPhase", None)
        if event is not None or phase is not None:
            c = {}
            if event is not None:
                c["sphn:hasContrastAgentAdministrationEvent"] = event
            if phase is not None:
                c["sphn:hasContrastAgentPhase"] = phase
            d["sphn:hasContrastAgentContext"] = [c]
    for list_key in ("sphn:hasActiveIngredient", "sphn:hasRadiopharmaceuticalAdministrationEvent"):
        if isinstance(d.get(list_key), dict):
            d[list_key] = [d[list_key]]
    return d


class Canonicalizer:
    """A canonical string for a JSON value, with the references to content items resolved"""

    def __init__(self, content_by_id: dict, ignored: set[str]):
        self.content_by_id, self.ignored, self.memo = content_by_id, ignored, {}

    def __call__(self, o, key=None) -> str:
        if isinstance(o, dict):
            ref = o.get("id")
            if ref is not None and set(o) <= {"id", "target_concept"} and ref in self.content_by_id:
                if ref not in self.memo:
                    self.memo[ref] = "REF" + self(self.content_by_id[ref])
                return self.memo[ref]
            return json.dumps({k: self(v, k) for k, v in o.items() if k not in self.ignored}, sort_keys=True, ensure_ascii=False)
        if isinstance(o, list):
            items = [self(x, key) for x in o]
            items = sorted(set(items)) if key == "sphn:hasImagingFrame" else sorted(items)
            return "[" + ",".join(items) + "]"
        return json.dumps(o, ensure_ascii=False)


def load_patient(paths: list[Path], ignored: set[str], convert: bool) -> Counter:
    """The canonical content items of a patient, counted per (concept, item)"""
    data = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
    if convert:
        data = [convert_2026_to_2027(d) for d in data]
    content_by_id = {item["id"]: item for d in data for items in d.get("content", {}).values() for item in items if "id" in item}
    canonical = Canonicalizer(content_by_id, ignored)
    return Counter((concept, canonical(item)) for d in data for concept, items in d.get("content", {}).items() for item in items)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("baseline_dir", type=Path)
    parser.add_argument("new_dir", type=Path)
    parser.add_argument("--ignore", nargs="*", default=[], help="Properties that are expected to change, e.g. sphn:hasStartDateTime")
    parser.add_argument("--convert-2026-to-2027", action="store_true", help="Convert the baseline from the SPHN schema 2026.1 structure")
    parser.add_argument("--examples", type=int, default=2, help="Items to show per side for a differing patient")
    args = parser.parse_args()

    ignored = ALWAYS_IGNORED | set(args.ignore)
    baseline, new = files_per_patient(args.baseline_dir), files_per_patient(args.new_dir)
    same = differ = 0
    for patient in sorted(set(baseline) | set(new)):
        if patient not in baseline or patient not in new:
            print(f"ONLY IN {'BASELINE' if patient in baseline else 'NEW'}: {patient}")
            differ += 1
            continue
        items_baseline = load_patient(baseline[patient], ignored, args.convert_2026_to_2027)
        items_new = load_patient(new[patient], ignored, False)
        if items_baseline == items_new:
            same += 1
            continue
        differ += 1
        only_baseline, only_new = items_baseline - items_new, items_new - items_baseline
        print(f"DIFFERS: {patient}: {sum(only_baseline.values())} items only in the baseline, {sum(only_new.values())} only in the new output")
        for side, items in (("BASELINE", only_baseline), ("NEW", only_new)):
            for (concept, item), n in list(items.items())[:args.examples]:
                print(f"   {side} {concept} x{n}: {item[:400]}")
    print(f"\npatients semantically identical: {same}, differing: {differ}")
    return 0 if differ == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
