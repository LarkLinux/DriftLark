"""Expose successful installer checkpoints without exporting raw installer logs."""
import json
from pathlib import Path
import tempfile

import libcalamares

STAGES = {"confirmed", "partitioned", "copied", "configured"}


def run():
    stage = libcalamares.job.configuration.get("checkpoint")
    if stage not in STAGES:
        return ("invalid_checkpoint", "")
    directory = Path("/run/driftlark-installer")
    try:
        directory.mkdir(mode=0o755, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                         dir=directory, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump({"lastCompleted": stage}, stream)
        try:
            temporary.chmod(0o644)
            temporary.replace(directory / "status.json")
        finally:
            temporary.unlink(missing_ok=True)
    except OSError:
        return ("checkpoint_unavailable", "")
    return None
