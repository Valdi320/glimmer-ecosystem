"""Validate or test explicitly supplied single-file code in a bounded offline laboratory."""
import argparse
import json
import sys
from .code_qa import validate,run
from .model_profiles import parse_arguments

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("validate","run"))
    parser.add_argument("--rust-toolchain",help="Explicit trusted local Rust toolchain; never discovered or downloaded.")
    args=parser.parse_args()
    try:
        # Keep caller's source/inputs off the command line.
        raw=sys.stdin.buffer.read(1_000_001)
        if len(raw)>1_000_000:raise ValueError("Input too large.")
        spec=validate(parse_arguments(raw.decode("utf-8")))
        if args.action=="validate":
            if args.rust_toolchain:raise ValueError("Toolchain only for run.")
            result={"status":"valid_input","language":spec["language"],"cases":len(spec["cases"])}
        else:result=run(spec,rust_toolchain=args.rust_toolchain)
        print(json.dumps(result,ensure_ascii=False))
        return 0 if result["status"] in ("valid_input","compile_pass","tests_pass") else 3
    except (ValueError,OSError,RuntimeError,TypeError,OverflowError,UnicodeError):
        print("QA unavailable or input refused. No successful test is claimed.",file=sys.stderr)
        return 2

if __name__=="__main__":sys.exit(main())
