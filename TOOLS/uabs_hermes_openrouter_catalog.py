"""Expose OpenRouter's live tool-capable catalog in Hermes pickers.

Hermes 0.20.x fetches the live catalog but intersects it with a small curated
manifest.  This process-local compatibility shim removes that allowlist while
retaining Hermes' tool-calling compatibility check and offline fallback.
"""
from __future__ import annotations

import functools
import inspect
import json
import urllib.request
from typing import Any, Callable, Iterable


def _supports_tools(item: Any) -> bool:
    if not isinstance(item, dict):
        return True
    params = item.get("supported_parameters")
    return not isinstance(params, list) or "tools" in params


def _is_free(pricing: Any) -> bool:
    if not isinstance(pricing, dict):
        return False
    try:
        return float(pricing.get("prompt", "0")) == 0 and float(pricing.get("completion", "0")) == 0
    except (TypeError, ValueError):
        return False


def _catalog_rows(
    live_items: Iterable[Any],
    *,
    silent_default: str = "",
) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in live_items:
        if not isinstance(item, dict) or not _supports_tools(item):
            continue
        model_id = str(item.get("id") or "").strip()
        if not model_id or model_id in seen:
            continue
        seen.add(model_id)
        description = "default" if model_id == silent_default else ("free" if _is_free(item.get("pricing")) else "")
        rows.append((model_id, description))
    if rows and not rows[0][1]:
        rows[0] = (rows[0][0], "recommended")
    return rows


def _call_fallback(
    fallback: Callable[..., list[tuple[str, str]]],
    /,
    **kwargs: Any,
) -> list[tuple[str, str]]:
    """Invoke *fallback* passing only the keyword arguments its signature accepts."""
    sig = inspect.signature(fallback)
    if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
        return fallback(**kwargs)
    filtered = {k: v for k, v in kwargs.items() if k in sig.parameters}
    return fallback(**filtered)


def _read_disk_snapshot(models: Any) -> Any:
    reader = getattr(models, "_read_openrouter_catalog_disk", None)
    if not callable(reader):
        return None
    try:
        return reader()
    except Exception:
        return None


def _write_disk_snapshot(models: Any, rows: list[tuple[str, str]]) -> None:
    writer = getattr(models, "_write_openrouter_catalog_disk", None)
    if not callable(writer):
        return
    try:
        from hermes_cli.model_catalog import manifest_written_at
        manifest_at = manifest_written_at()
    except Exception:
        manifest_at = 0.0
    try:
        writer(rows, manifest_at)
    except Exception:
        pass


def _trigger_swr_refresh(models: Any) -> None:
    spawner = getattr(models, "_spawn_swr_refresh", None)
    if not callable(spawner):
        return
    try:
        spawner("openrouter")
    except Exception:
        pass


_live_catalog_cache: list[tuple[str, str]] | None = None


def install() -> None:
    """Patch the dedicated Hermes process; safe to call more than once."""
    global _live_catalog_cache
    import hermes_cli.models as models

    if getattr(models, "_uabs_live_openrouter_catalog", False):
        return

    _live_catalog_cache = None
    fallback: Callable[..., list[tuple[str, str]]] = models.fetch_openrouter_models

    def _get_cached() -> list[tuple[str, str]] | None:
        if _live_catalog_cache is not None:
            return _live_catalog_cache
        if hasattr(models, "_openrouter_catalog_cache"):
            cached = getattr(models, "_openrouter_catalog_cache")
            if cached is not None:
                return cached
        return None

    def _set_cached(rows: list[tuple[str, str]] | None) -> None:
        global _live_catalog_cache
        _live_catalog_cache = rows
        if hasattr(models, "_openrouter_catalog_cache"):
            models._openrouter_catalog_cache = rows

    @functools.wraps(fallback)
    def fetch_openrouter_models(
        timeout: float = 8.0,
        *,
        force_refresh: bool = False,
        cache_only: bool = False,
        **extra_kwargs: Any,
    ) -> list[tuple[str, str]]:
        if not force_refresh:
            cached = _get_cached()
            if cached is not None:
                return list(cached)
        if cache_only and not force_refresh:
            snapshot = _read_disk_snapshot(models)
            if snapshot is not None:
                if not getattr(snapshot, "in_ttl", True) or not getattr(snapshot, "matches_manifest", True):
                    _trigger_swr_refresh(models)
                curated = list(snapshot.curated)
                _set_cached(curated)
                return list(curated)
            _trigger_swr_refresh(models)
            return _call_fallback(
                fallback,
                timeout=timeout,
                force_refresh=force_refresh,
                cache_only=True,
                **extra_kwargs,
            )
        try:
            request = urllib.request.Request(
                models._OPENROUTER_CATALOG_URL,
                headers={"Accept": "application/json"},
            )
            with models._urlopen_model_catalog_request(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode())
            live_items = payload.get("data", [])
            if not isinstance(live_items, list):
                raise ValueError("OpenRouter catalog data is not a list")

            seeder = getattr(models, "_seed_reasoning_caps", None)
            if callable(seeder) and hasattr(models, "_openrouter_reasoning_caps_cache"):
                seeded = seeder(models._OPENROUTER_CATALOG_URL, live_items)
                if getattr(models, "_openrouter_reasoning_caps_cache") is None and seeded is not None:
                    models._openrouter_reasoning_caps_cache = seeded
            rows = _catalog_rows(
                live_items,
                silent_default=models.get_preferred_silent_default_model("openrouter"),
            )
            if not rows:
                raise ValueError("OpenRouter returned no tool-capable models")
            _set_cached(rows)
            _write_disk_snapshot(models, rows)
            return list(rows)
        except Exception:
            return _call_fallback(
                fallback,
                timeout=timeout,
                force_refresh=force_refresh,
                cache_only=cache_only,
                **extra_kwargs,
            )

    fetch_openrouter_models._uabs_live_catalog = True  # type: ignore[attr-defined]
    models.fetch_openrouter_models = fetch_openrouter_models
    models._uabs_live_openrouter_catalog = True

    original_clear = getattr(models, "clear_provider_models_cache", None)
    if callable(original_clear) and not getattr(original_clear, "_uabs_clears_live_catalog", False):
        @functools.wraps(original_clear)
        def clear_provider_models_cache(provider: str | None = None) -> None:
            if provider is None or str(provider).strip().lower() == "openrouter":
                _set_cached(None)
            original_clear(provider)

        clear_provider_models_cache._uabs_clears_live_catalog = True  # type: ignore[attr-defined]
        models.clear_provider_models_cache = clear_provider_models_cache

    try:
        import hermes_cli.model_switch_providers as model_switch
    except ModuleNotFoundError as exc:
        if exc.name != "hermes_cli.model_switch_providers":
            raise
        import hermes_cli.model_switch as model_switch

    original_picker = model_switch.list_picker_providers
    if getattr(original_picker, "_uabs_openrouter_uncapped", False):
        return

    @functools.wraps(original_picker)
    def list_picker_providers(*args: Any, **kwargs: Any) -> list[dict]:
        bound = inspect.signature(original_picker).bind_partial(*args, **kwargs)
        requested_limit = bound.arguments.get("max_models")
        bound.arguments["max_models"] = None
        providers = original_picker(*bound.args, **bound.kwargs)
        if requested_limit is not None:
            for provider in providers:
                if str(provider.get("slug") or "").lower() != "openrouter":
                    provider["models"] = list(provider.get("models") or [])[: int(requested_limit)]
        return providers

    list_picker_providers._uabs_openrouter_uncapped = True  # type: ignore[attr-defined]
    model_switch.list_picker_providers = list_picker_providers
