"""UI string tables: one YAML file per language plus a shared `common` file."""

from collections.abc import Iterable
from pathlib import Path

import yaml


def load_yaml(path: str | Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding='utf-8')) or {}


def merge_with_concat(
    common: dict[str, str],
    locale: dict[str, str],
) -> dict[str, str]:
    """Merge shared and locale-specific UI strings.

    Keys present in both dicts are concatenated as "common locale"
    (e.g. an emoji prefix plus the translated label). Keys present in
    only one dict are kept as-is.
    """

    return {
        key: (
            f'{common[key]} {locale[key]}'
            if key in common and key in locale
            else common[key]
            if key in common
            else locale[key]
        )
        for key in common.keys() | locale.keys()
    }


def load_locales(
    strings_dir: str | Path,
    langs: Iterable[str],
    common: str = 'common.yaml',
) -> dict[str, dict[str, str]]:
    """`{lang: strings}` from `<strings_dir>/<lang>.yaml`, each merged with
    `<strings_dir>/<common>` (absent: no shared strings)."""

    strings_dir = Path(strings_dir)
    common_path = strings_dir / common
    shared = load_yaml(common_path) if common_path.exists() else {}
    return {
        lang: merge_with_concat(shared, load_yaml(strings_dir / f'{lang}.yaml')) for lang in langs
    }
