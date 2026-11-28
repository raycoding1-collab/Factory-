"""Spec loader. spec/line_spec.yaml is the single source of truth for every number."""
import functools
import os

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC_PATH = os.path.join(ROOT, "spec", "line_spec.yaml")


@functools.lru_cache(maxsize=None)
def load_spec(path=SPEC_PATH):
    with open(path) as f:
        return yaml.safe_load(f)


def S():
    return load_spec()


def mm(v):
    """mm -> m for scalars or sequences."""
    if isinstance(v, (list, tuple)):
        return [x / 1000.0 for x in v]
    return v / 1000.0
