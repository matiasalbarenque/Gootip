"""Keep raw Terraform output local and publish an allowlisted failure summary."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
from pathlib import Path

from summarize_private_plan_diagnostic import summarize_diagnostic


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=("init", "apply"), required=True)
    parser.add_argument("--log-file", type=Path, required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command or command[0] != "terraform":
        parser.error("an explicit terraform command is required after --")

    try:
        with open(
            args.log_file, "w", opener=lambda path, flags: os.open(path, flags, 0o600)
        ) as log:
            os.chmod(args.log_file, 0o600)
            result = subprocess.run(
                command, stdout=log, stderr=subprocess.STDOUT, check=False
            )
        contents = args.log_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        print(
            "::error::Terraform execution or local diagnostic capture failed; private details withheld."
        )
        return 1

    if result.returncode:
        details = summarize_diagnostic(contents)
        status = f"Terraform {args.stage} failed (exit {result.returncode})."
        # Only the allowlisted summary reaches GitHub, never Terraform's raw output.
        annotation = (
            (status + "\n" + details)
            .replace("%", "%25")
            .replace("\r", "%0D")
            .replace("\n", "%0A")
        )
        print(f"::error title=Terraform {args.stage} failed::{annotation}")
    else:
        status = f"Terraform {args.stage} completed successfully (exit 0)."
        match = re.search(
            r"Apply complete! Resources: \d+ added, \d+ changed, \d+ destroyed\.",
            contents,
        )
        details = match.group(0) if match else ""
    print(status)
    if details:
        print(details)
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        try:
            with Path(summary_path).open("a") as summary:
                summary.write(f"\n### Terraform {args.stage}\n\n{status}\n\n")
                summary.write(
                    "\n".join(f"- {line}" for line in details.splitlines()) + "\n"
                )
        except OSError:
            print(
                "::warning::Terraform summary could not be saved; sanitized diagnostic is in this step's log."
            )
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
