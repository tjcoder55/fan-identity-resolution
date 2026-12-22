"""Generic cleaning runner, driven by scripts/common/source_configs.py.

Replaces the 6 individual clean_*.py scripts. Two modes:

Full chain (mirrors what e.g. clean_salesforce.py used to do end to end):
    python clean_pipeline.py --source salesforce

Single step (used by Airflow so each cleaning step is its own task -- reads
one CSV, applies exactly one step from the source's config, writes one CSV):
    python clean_pipeline.py --source salesforce --step-index 0 --in IN.csv --out OUT.csv

For a single-step run of the "route_organizations" step specifically, pass
--out-organizations too, since that step produces two outputs, not one.

Prepare (used by Airflow as the first task in a source's chain -- reads the
raw export, selects/renames columns, writes the starting point for the
--step-index chain that follows):
    python clean_pipeline.py --source salesforce --prepare --out OUT.csv
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from common import quirks  # noqa: F401,E402  (import side effect: registers quirk steps)
from common.cleaning_steps import STEP_REGISTRY  # noqa: E402
from common.source_configs import SOURCE_CONFIGS  # noqa: E402

RAW_DIR = Path(__file__).parent.parent / "Raw_Data"
INTERIM_DIR = Path(__file__).parent.parent / "data" / "interim"


def run_step(df: pd.DataFrame, step_name: str, params: dict):
    func = STEP_REGISTRY[step_name]
    return func(df, **params)


def run_prepare(source: str, out_path: Path):
    config = SOURCE_CONFIGS[source]
    df = pd.read_csv(RAW_DIR / config.raw_filename, dtype=str)
    df = df[config.keep_columns].copy().rename(columns=config.rename_map)
    df.to_csv(out_path, index=False)
    print(f"{source} prepare: {len(df)} rows -> {out_path}")


def run_full_chain(source: str):
    config = SOURCE_CONFIGS[source]

    df = pd.read_csv(RAW_DIR / config.raw_filename, dtype=str)
    rows_in = len(df)

    df = df[config.keep_columns].copy().rename(columns=config.rename_map)

    organizations = None
    for step_name, params in config.steps:
        result = run_step(df, step_name, params)
        if step_name == "route_organizations":
            df, organizations = result
        else:
            df = result

    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(INTERIM_DIR / config.people_output_filename, index=False)

    print(f"=== clean_pipeline.py summary ({source}) ===")
    print(f"rows in:              {rows_in}")
    print(f"people rows written:  {len(df)}")

    if organizations is not None:
        assert config.organizations_output_filename, (
            f"{source} config produced an organizations split but has no "
            "organizations_output_filename set"
        )
        organizations.to_csv(INTERIM_DIR / config.organizations_output_filename, index=False)
        print(f"organizations routed out: {len(organizations)}")


def run_single_step(source: str, step_index: int, in_path: Path, out_path: Path, out_organizations_path: Path | None):
    config = SOURCE_CONFIGS[source]
    step_name, params = config.steps[step_index]

    df = pd.read_csv(in_path, dtype=str)
    result = run_step(df, step_name, params)

    if step_name == "route_organizations":
        people, organizations = result
        people.to_csv(out_path, index=False)
        if out_organizations_path is not None:
            organizations.to_csv(out_organizations_path, index=False)
        print(f"{source} step {step_index} ({step_name}): {len(people)} people, {len(organizations)} organizations")
    else:
        result.to_csv(out_path, index=False)
        print(f"{source} step {step_index} ({step_name}): {len(result)} rows")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, choices=sorted(SOURCE_CONFIGS))
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--step-index", type=int, default=None)
    parser.add_argument("--in", dest="in_path", type=Path, default=None)
    parser.add_argument("--out", dest="out_path", type=Path, default=None)
    parser.add_argument("--out-organizations", dest="out_organizations_path", type=Path, default=None)
    args = parser.parse_args()

    if args.prepare:
        if args.out_path is None:
            parser.error("--prepare requires --out")
        run_prepare(args.source, args.out_path)
    elif args.step_index is None:
        run_full_chain(args.source)
    else:
        if args.in_path is None or args.out_path is None:
            parser.error("--step-index requires --in and --out")
        run_single_step(args.source, args.step_index, args.in_path, args.out_path, args.out_organizations_path)


if __name__ == "__main__":
    main()
