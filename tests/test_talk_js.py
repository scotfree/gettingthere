"""Runs the voice-dialogue tests (tests/talk.test.js) under Node, when Node is available."""
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_talk_dialogue():
    out = subprocess.run(["node", str(Path(__file__).with_name("talk.test.js"))], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr + out.stdout
