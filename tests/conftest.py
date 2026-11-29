import copy
import json
from pathlib import Path

import pytest

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "lead-router.raw.json"


@pytest.fixture
def wf():
    return copy.deepcopy(json.loads(EXAMPLE.read_text()))


def leaves(node, path=""):
    """All (path, value) leaves, used to prove nothing else changed."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from leaves(v, f"{path}.{k}" if path else k)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from leaves(v, f"{path}[{i}]")
    else:
        yield path, node
