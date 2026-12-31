#!/usr/bin/env python3
"""Check or apply optional source patches to an Ovis v0.5.19 checkout."""
import argparse
from pathlib import Path
import subprocess

BASE = "4f89e4a9521010953ed981c41ba93e6733f4ded4"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--part", choices=["mod", "fix", "both"], default="mod")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--remove", action="store_true")
    args = parser.parse_args()

    def git(*argv):
        return subprocess.check_output(["git", "-C", str(args.checkout), *argv], text=True).strip()

    if git("rev-parse", "HEAD") != BASE or git("rev-parse", "--show-prefix"):
        parser.error("use the root of an official Ovis v0.5.19 checkout")
    parts = ["mod", "fix"] if args.part == "both" else [args.part]
    patches = [str(Path(__file__).with_name(part + ".patch").resolve()) for part in parts]
    flags = ["--reverse"] if args.remove else []
    # The index records the exact applied tree. Never erase a later edit.
    if args.remove:
        if git("diff", "--name-only"):
            parser.error("save unstaged edits first")
        names = set(git("diff", "--cached", "--name-only").splitlines())
        expected = {line.split(" b/", 1)[1] for patch in patches for line in Path(patch).read_text().splitlines()
                    if line.startswith("diff --git ")}
        if names != expected:
            parser.error("select the same parts as on install, with no other staged changes")
        for patch in patches:
            for line in Path(patch).read_text().splitlines():
                if line.startswith("diff --git "):
                    path = line.split(" b/", 1)[1]
                if line.startswith("index ") and not git("rev-parse", ":" + path).startswith(line.split("..")[1].split()[0]):
                    parser.error("modified file: " + path)
    elif git("status", "--porcelain", "--untracked-files=normal"):
        parser.error("use a clean checkout with no staged or untracked edits")
    git("apply", "--index", "--check", *flags, *patches)
    if args.apply or args.remove:
        git("apply", "--index", *flags, *patches)
        print("Removed" if args.remove else "Applied", *parts)
    else:
        print("Ready", *parts)


if __name__ == "__main__":
    main()
