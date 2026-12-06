"""Shared local AI backend for XI: Forever Offline (Ollama + OpenAI-compatible llama.cpp / llama-swap).

Standard library only (the packaged launcher has no third-party Python packages).
Reads settings from <kit>/squad-chat/config.json with optional environment overrides:
  XIFO_AI_BACKEND   "auto" (default), "ollama", or "openai" / "llama.cpp" / "llama-swap"
  XIFO_AI_URL       base URL (e.g. http://127.0.0.1:8080)
  XIFO_AI_MODEL     model ID / alias (e.g. gemma4-12b or qwen4-35b:nothink)
  XIFO_AI_API_KEY   Bearer token (falls back to api_key_env, LLAMA_API_KEY, LLAMA_SWAP_API_KEY, OPENAI_API_KEY)

API keys are sent only in the Authorization header and are never written to logs.
"""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_OPENAI_URL = "http://127.0.0.1:8080"
DEFAULT_MODEL = "gemma4:12b"
DEFAULT_FALLBACK_MODEL = "mistral-nemo:latest"

OPENAI_BACKENDS = frozenset({
    "openai", "llama.cpp", "llamacpp", "llama-cpp", "llama_cpp",
    "llama-swap", "llamaswap", "llama_swap", "vllm", "lmstudio",
})
THINKING_MODELS = ("gemma4", "qwen3", "qwen4", "deepseek-r1", "gpt-oss", "magistral", "flint")
_NO_TEMPLATE_KWARGS_MODELS: set[str] = set()


def normalize_base_url(url: str | None, default: str = DEFAULT_OLLAMA_URL) -> str:
    """Normalize a server URL to its root origin/prefix (stripping trailing /v1 or /v1/chat/completions)."""
    raw = (url or "").strip() or default
    raw = raw.rstrip("/")
    for suffix in ("/v1/chat/completions", "/api/chat", "/v1"):
        if raw.lower().endswith(suffix):
            raw = raw[: -len(suffix)].rstrip("/")
    return raw or default


def is_openai_backend(cfg: dict | None = None, backend: str | None = None, url: str | None = None) -> bool:
    """True when requests should use the OpenAI-compatible API (/v1/chat/completions, /v1/models)."""
    cfg = cfg if isinstance(cfg, dict) else {}
    raw_backend = (
        backend
        if backend is not None
        else (os.environ.get("XIFO_AI_BACKEND") or cfg.get("backend") or "auto")
    )
    b = str(raw_backend).strip().lower()
    if b == "ollama":
        return False
    if b in OPENAI_BACKENDS:
        return True
    # "auto": detect OpenAI-compatible servers by explicit api_url, /v1 suffix, or non-11434 port.
    if cfg.get("api_url") or os.environ.get("XIFO_AI_URL"):
        return True
    target = (url if url is not None else (cfg.get("api_url") or cfg.get("ollama_url") or "")).strip()
    if not target:
        return False
    if target.rstrip("/").lower().endswith("/v1"):
        return True
    try:
        parsed = urllib.parse.urlparse(target)
        if parsed.port is not None and parsed.port != 11434:
            return True
    except ValueError:
        pass
    return False


def resolve_api_key(cfg: dict | None = None, kit: str | None = None) -> str:
    """Resolve an optional Bearer API key from env, key file, or config. Never logs or prints the value."""
    cfg = cfg if isinstance(cfg, dict) else {}
    env_override = os.environ.get("XIFO_AI_API_KEY", "").strip()
    if env_override:
        return env_override
    env_name = str(cfg.get("api_key_env") or "").strip()
    if env_name:
        val = os.environ.get(env_name, "").strip()
        if val:
            return val
    key_file = str(cfg.get("api_key_file") or "").strip()
    if key_file:
        path = key_file if os.path.isabs(key_file) or not kit else os.path.join(kit, key_file)
        try:
            with open(path, encoding="utf-8-sig") as handle:
                val = handle.read().strip()
            if val:
                return val
        except OSError:
            pass
    explicit = str(cfg.get("api_key") or "").strip()
    if explicit:
        return explicit
    for fallback_env in ("LLAMA_API_KEY", "LLAMA_SWAP_API_KEY", "OPENAI_API_KEY"):
        val = os.environ.get(fallback_env, "").strip()
        if val:
            return val
    return ""


def endpoint_url(cfg: dict | None = None) -> str:
    """Return the normalized base URL for the configured backend."""
    cfg = cfg if isinstance(cfg, dict) else {}
    env_url = os.environ.get("XIFO_AI_URL", "").strip()
    if env_url:
        return normalize_base_url(env_url, DEFAULT_OPENAI_URL)
    if is_openai_backend(cfg):
        raw = cfg.get("api_url") or cfg.get("ollama_url") or DEFAULT_OPENAI_URL
        return normalize_base_url(raw, DEFAULT_OPENAI_URL)
    raw = cfg.get("ollama_url") or cfg.get("api_url") or DEFAULT_OLLAMA_URL
    return normalize_base_url(raw, DEFAULT_OLLAMA_URL)


def load_config(kit: str) -> dict:
    """Read <kit>/squad-chat/config.json merged with environment overrides."""
    raw = {}
    path = os.path.join(kit, "squad-chat", "config.json")
    try:
        with open(path, encoding="utf-8-sig") as handle:
            loaded = json.load(handle)
        if isinstance(loaded, dict):
            raw = loaded
    except (OSError, ValueError):
        pass
    backend = (os.environ.get("XIFO_AI_BACKEND") or raw.get("backend") or "auto").strip().lower()
    use_openai = is_openai_backend(raw, backend=backend)
    url = endpoint_url(raw)
    model = (os.environ.get("XIFO_AI_MODEL") or raw.get("model") or DEFAULT_MODEL).strip()
    fallback = (
        os.environ.get("XIFO_AI_FALLBACK_MODEL")
        if os.environ.get("XIFO_AI_FALLBACK_MODEL") is not None
        else raw.get("fallback_model", DEFAULT_FALLBACK_MODEL)
    )
    return {
        "backend": "openai" if use_openai else "ollama",
        "raw_backend": backend,
        "url": url,
        "ollama_url": url,
        "api_url": raw.get("api_url", ""),
        "model": model,
        "fallback_model": fallback or "",
        "api_key": resolve_api_key(raw, kit=kit) if use_openai else "",
        "api_key_env": raw.get("api_key_env", ""),
        "disable_thinking": raw.get("disable_thinking", True) is not False,
        "raw": raw,
    }


def auth_headers(api_key: str = "", extra: dict | None = None) -> dict:
    headers = dict(extra or {})
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def _get_json(url: str, api_key: str = "", timeout: float = 3.0):
    req = urllib.request.Request(url, headers=auth_headers(api_key), method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", "replace")
    return json.loads(raw) if raw.strip() else {}


def _post_json(url: str, body: dict | None = None, api_key: str = "", timeout: float = 60.0):
    data = json.dumps(body).encode("utf-8") if body is not None else b""
    headers = auth_headers(api_key, {"Content-Type": "application/json"} if body is not None else {})
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", "replace")
    return json.loads(raw) if raw.strip() else {}


def list_models(url: str, api_key: str = "", backend: str = "auto", timeout: float = 3.0) -> list[str] | None:
    """Return available model IDs, or None if the server is unreachable."""
    base = normalize_base_url(url)
    use_openai = is_openai_backend(backend=backend, url=url)
    try:
        if use_openai:
            data = _get_json(base + "/v1/models", api_key=api_key, timeout=timeout)
            items = data.get("data") if isinstance(data, dict) else []
            return [str(m.get("id", "")) for m in (items or []) if isinstance(m, dict) and m.get("id")]
        data = _get_json(base + "/api/tags", timeout=timeout)
        return [str(m.get("name", "")) for m in (data.get("models") or []) if isinstance(m, dict) and m.get("name")]
    except Exception:
        return None


def server_reachable(url: str, api_key: str = "", backend: str = "auto", timeout: float = 2.0) -> bool:
    """True if the configured AI server responds."""
    base = normalize_base_url(url)
    use_openai = is_openai_backend(backend=backend, url=url)
    if use_openai:
        for path in ("/v1/models", "/running", "/health"):
            try:
                _get_json(base + path, api_key=api_key, timeout=timeout)
                return True
            except Exception:
                continue
        return False
    return list_models(base, backend="ollama", timeout=timeout) is not None


def running_models(url: str, api_key: str = "", backend: str = "auto", timeout: float = 3.0) -> list[dict]:
    """Return currently loaded models in a normalized list of dicts."""
    base = normalize_base_url(url)
    use_openai = is_openai_backend(backend=backend, url=url)
    if not use_openai:
        data = _get_json(base + "/api/ps", timeout=timeout)
        out = []
        for m in data.get("models") or []:
            name = m.get("name") or m.get("model") or ""
            if name:
                out.append({"name": name, "state": "loaded"})
        return out
    # llama-swap exposes GET /running -> {"running": [{"model": "...", "state": "ready"}, ...]}
    try:
        data = _get_json(base + "/running", api_key=api_key, timeout=timeout)
        items = data.get("running") if isinstance(data, dict) else None
        if isinstance(items, list):
            out = []
            for m in items:
                if isinstance(m, str):
                    out.append({"name": m, "state": "ready"})
                elif isinstance(m, dict):
                    name = m.get("model") or m.get("id") or m.get("name") or ""
                    if name:
                        out.append({"name": str(name), "state": str(m.get("state") or "ready")})
            return out
    except Exception:
        pass
    # Fallback for plain llama-server or llama-swap without /running: inspect /v1/models status.
    try:
        data = _get_json(base + "/v1/models", api_key=api_key, timeout=timeout)
        out = []
        for m in data.get("data") or []:
            if not isinstance(m, dict) or not m.get("id"):
                continue
            status = m.get("status")
            if isinstance(status, dict):
                if status.get("value") in ("loaded", "ready", "running"):
                    out.append({"name": str(m["id"]), "state": str(status.get("value"))})
            elif m.get("owned_by") == "llamacpp":
                out.append({"name": str(m["id"]), "state": "loaded"})
        return out
    except Exception:
        return []


def unload_models(url: str, api_key: str = "", backend: str = "auto", names: list[str] | None = None,
                  timeout: float = 10.0) -> list[str]:
    """Ask the server to unload loaded models (llama-swap or Ollama). Returns unloaded names."""
    base = normalize_base_url(url)
    use_openai = is_openai_backend(backend=backend, url=url)
    unloaded = []
    if not use_openai:
        targets = names
        if targets is None:
            try:
                targets = [m["name"] for m in running_models(base, backend="ollama", timeout=2.0)]
            except Exception:
                return []
        for name in targets:
            try:
                _post_json(base + "/api/generate", {"model": name, "keep_alive": 0}, timeout=timeout)
                unloaded.append(name)
            except Exception:
                pass
        return unloaded

    targets = names
    if targets is None:
        targets = [m["name"] for m in running_models(base, api_key=api_key, backend="openai", timeout=2.0)]
    if not targets:
        return []
    for name in targets:
        encoded = urllib.parse.quote(name, safe="")
        try:
            _post_json(base + f"/api/models/unload/{encoded}", None, api_key=api_key, timeout=timeout)
            unloaded.append(name)
            continue
        except Exception:
            pass
    if not unloaded:
        # Older llama-swap versions expose GET /unload to evict all active models.
        try:
            req = urllib.request.Request(base + "/unload", headers=auth_headers(api_key), method="GET")
            with urllib.request.urlopen(req, timeout=timeout):
                unloaded.extend(targets)
        except Exception:
            pass
    return unloaded


def strip_thinking(text: str | None, json_mode: bool = False) -> str:
    """Remove <think>...</think> reasoning blocks and optional markdown JSON fences."""
    out = str(text or "")
    out = re.sub(r"(?is)<(think|thought|thinking)>.*?</\1>", "", out)
    out = re.sub(r"(?is)^.*?</(think|thought|thinking)>", "", out)
    out = out.strip()
    if json_mode:
        fenced = re.fullmatch(r"(?s)\s*```(?:json)?\s*(.*?)\s*```\s*", out)
        if fenced:
            out = fenced.group(1).strip()
    return out


def _wants_no_thinking(model: str, disable_thinking: bool) -> bool:
    if not disable_thinking:
        return False
    low = str(model or "").lower()
    # Respect explicit llama-swap effort/nothink variants (e.g. qwen4-35b:nothink, qwen4-35b:low).
    if ":" in low and low.rsplit(":", 1)[1] in ("nothink", "low", "med", "medium", "high", "xhigh"):
        return False
    base = low.split(":", 1)[0]
    return base.startswith(THINKING_MODELS)


def chat_completion(
    url: str,
    model: str,
    messages: list[dict],
    options: dict | None = None,
    json_mode: bool = False,
    timeout: float = 120.0,
    api_key: str = "",
    backend: str = "auto",
    keep_alive: str = "30m",
    disable_thinking: bool = True,
) -> tuple[str | None, str | None]:
    """Send a chat completion request to either OpenAI-compatible (llama.cpp / llama-swap) or Ollama.
    Returns (content, finish_reason)."""
    base = normalize_base_url(url)
    use_openai = is_openai_backend(backend=backend, url=url)
    opts = dict(options or {})

    if not use_openai:
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": opts,
            "keep_alive": keep_alive,
        }
        if json_mode:
            payload["format"] = "json"
        if disable_thinking and str(model).split(":")[0].lower().startswith(THINKING_MODELS):
            payload["think"] = False
        body = _post_json(base + "/api/chat", payload, timeout=timeout)
        content = body.get("message", {}).get("content")
        return content, body.get("done_reason")

    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
    }
    if opts.get("temperature") is not None:
        payload["temperature"] = float(opts["temperature"])
    if opts.get("top_p") is not None:
        payload["top_p"] = float(opts["top_p"])
    if opts.get("top_k") is not None:
        payload["top_k"] = int(opts["top_k"])
    if opts.get("num_predict") is not None:
        payload["max_tokens"] = int(opts["num_predict"])
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    use_template_kwargs = _wants_no_thinking(model, disable_thinking) and model not in _NO_TEMPLATE_KWARGS_MODELS
    if use_template_kwargs:
        payload["chat_template_kwargs"] = {"enable_thinking": False}

    try:
        body = _post_json(base + "/v1/chat/completions", payload, api_key=api_key, timeout=timeout)
    except urllib.error.HTTPError as exc:
        if exc.code == 400 and use_template_kwargs:
            _NO_TEMPLATE_KWARGS_MODELS.add(model)
            payload.pop("chat_template_kwargs", None)
            body = _post_json(base + "/v1/chat/completions", payload, api_key=api_key, timeout=timeout)
        else:
            raise

    choices = body.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        return None, None
    msg = choices[0].get("message") or {}
    content = msg.get("content")
    finish_reason = choices[0].get("finish_reason")
    if content is not None:
        content = strip_thinking(content, json_mode=json_mode)
    return content, finish_reason
