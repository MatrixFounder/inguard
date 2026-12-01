"""Sweeps over the public surface that catch a class move or an exception defect anywhere (Task 002-32).

- `typing.get_type_hints` must resolve on every class in `__all__` of every public package
  (a class moved into an internal module with `from __future__ import annotations` loses the names
  its string annotations need; pydantic, cattrs and typeguard then fail).
- Every public exception class survives pickle (protocols 0-5), `copy` and `deepcopy` with its state
  (class, `args`, `code`, `__notes__`, extra attributes).
"""

from __future__ import annotations

import copy
import importlib
import inspect
import pickle
import pkgutil
import re
import tomllib
import typing
from pathlib import Path

import pytest

import inguard


def _public_packages() -> list[str]:
    names = ["inguard"]
    for mod in pkgutil.iter_modules(inguard.__path__):
        if not mod.name.startswith("_"):
            names.append(f"inguard.{mod.name}")
    return names


def _optional_import_names() -> set[str]:
    """Import names of every package declared in `[project.optional-dependencies]` (all extras)."""
    pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
    extras = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["optional-dependencies"]
    # Distribution name -> import name, only where they differ.
    renamed = {"pytest-asyncio": "pytest_asyncio", "build": "build"}
    names: set[str] = set()
    for reqs in extras.values():
        for req in reqs:
            dist = re.split(r"[<>=!~;\[ ]", req, maxsplit=1)[0].strip().lower()
            names.add(renamed.get(dist, dist.replace("-", "_")))
    return names


# A package that an extra leaves uninstalled (the sidecar's dependencies, the dev tools).
_OPTIONAL_THIRD_PARTY = _optional_import_names()


def _optional_missing(exc: ImportError) -> bool:
    """True only for a `ModuleNotFoundError` naming an optional third-party package that is absent."""
    return (
        isinstance(exc, ModuleNotFoundError)
        and exc.name is not None
        and exc.name.split(".")[0] in _OPTIONAL_THIRD_PARTY
    )


def _load(name: str):  # type: ignore[no-untyped-def]
    try:
        return importlib.import_module(name)
    except ImportError as exc:
        if _optional_missing(exc):  # an optional extra is not installed: skip, name it
            pytest.skip(f"{name}: optional package {exc.name!r} not installed")
        raise  # any other broken import of an inguard module is a failure


@pytest.mark.parametrize("pkg", _public_packages())
def test_get_type_hints_resolves_on_every_public_class(pkg: str) -> None:
    mod = _load(pkg)
    exported = getattr(mod, "__all__", None)
    assert exported is not None, f"{pkg} has no __all__"
    checked = 0
    for name in exported:
        obj = getattr(mod, name)
        if not inspect.isclass(obj):
            continue
        try:
            typing.get_type_hints(obj)
        except Exception as exc:  # noqa: BLE001 - the message names the class
            raise AssertionError(f"get_type_hints({pkg}.{name}) failed: {exc!r}") from exc
        checked += 1
    if pkg in ("inguard.span", "inguard.core"):
        assert checked >= 3, f"{pkg}: classes checked"


def _exception_classes() -> dict[str, type[BaseException]]:
    found: dict[str, type[BaseException]] = {}
    for info in pkgutil.walk_packages(inguard.__path__, "inguard."):
        try:
            mod = importlib.import_module(info.name)
        except ImportError as exc:
            if _optional_missing(exc):
                continue
            raise
        for name, obj in vars(mod).items():
            if (
                inspect.isclass(obj)
                and issubclass(obj, BaseException)
                and obj.__module__.startswith("inguard")
                and not obj.__name__.startswith("_")
            ):
                found[f"{obj.__module__}.{obj.__qualname__}"] = obj
    return found


# One constructor call per public exception class; a new class without an entry fails the sweep.
_BUILDERS = {
    "SpanInputError": lambda c: c("unit_index_not_increasing", "msg one"),
    "CanonicalError": lambda c: c("non_finite_number", "msg two"),
    "FenceError": lambda c: c("invalid_lang", "msg three"),
    "OutputOptionsError": lambda c: c("fragment_too_short", "msg four"),
    "SidecarError": lambda c: c("model_sha256_mismatch", "msg five"),
    "WindowExceedsMaxTokens": lambda c: c(777),
    "TokenizerError": lambda c: c("tokenizer_error", "msg six"),
    "SeverityError": lambda c: c("msg seven"),
    "AuditError": lambda c: c("msg eight"),
    "PolicyError": lambda c: c("msg nine"),
}


def test_every_public_exception_class_round_trips_through_pickle() -> None:
    classes = _exception_classes()
    assert classes, "no exception classes found"
    seen = {cls.__name__ for cls in classes.values()}
    missing = seen - set(_BUILDERS)
    assert not missing, f"add a pickle builder for: {sorted(missing)}"
    for qual, cls in classes.items():
        err = _BUILDERS[cls.__name__](cls)
        err.add_note("a note")
        err.extra = {"k": [1, 2]}  # type: ignore[attr-defined]
        copies = [copy.copy(err), copy.deepcopy(err)]
        copies += [pickle.loads(pickle.dumps(err, proto)) for proto in range(pickle.HIGHEST_PROTOCOL + 1)]
        for back in copies:
            assert type(back) is type(err), qual
            assert str(back) == str(err), qual
            assert back.args == err.args, qual
            assert getattr(back, "code", None) == getattr(err, "code", None), qual
            assert getattr(back, "token_count", None) == getattr(err, "token_count", None), qual
            assert back.__notes__ == ["a note"], qual
            assert vars(back) == vars(err), qual


def test_optional_import_names_come_from_pyproject() -> None:
    assert {"onnxruntime", "tokenizers", "starlette", "uvicorn", "anyio", "numpy"} <= _OPTIONAL_THIRD_PARTY
    assert "fastapi" not in _OPTIONAL_THIRD_PARTY
