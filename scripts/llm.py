"""One place that talks to the language model, so the rest of the code does not care which one.

Settings (environment variables or .env):
    LLM_PROVIDER   ollama (default, runs on your laptop)  or  openai (any OpenAI-compatible API)
    OLLAMA_URL     default http://localhost:11434/api/chat
    OLLAMA_MODEL   default llama3.1:8b
    LLM_BASE_URL   for openai, e.g. https://api.groq.com/openai/v1
                   or https://generativelanguage.googleapis.com/v1beta/openai
    LLM_MODEL      for openai, the model name your provider lists
    LLM_API_KEY    for openai. Keep it in .env or a server secret, never in the code.

Every error is raised as LLMError, which is an OSError, so callers that already handle
"could not reach the model" keep working.
"""
import json
import os
import time
from urllib import error, request

try:                                   # load .env when a script is run on its own
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


class LLMError(OSError):
    pass


def provider():
    return os.getenv("LLM_PROVIDER", "ollama").strip().lower()


def model_name():
    if provider() == "openai":
        return os.getenv("LLM_MODEL", "").strip() or "unset"
    return os.getenv("OLLAMA_MODEL", "llama3.1:8b")


def configured():
    """True when there is enough configuration to try a call."""
    if provider() == "openai":
        return bool(os.getenv("LLM_API_KEY", "").strip() and os.getenv("LLM_MODEL", "").strip())
    return True


def describe():
    where = "hosted API" if provider() == "openai" else "local Ollama"
    return f"{model_name()} ({where})"


def _post(url, body, headers, timeout):
    # Python's default "Python-urllib" User-Agent is blocked by some API gateways (Cloudflare error 1010)
    headers = {"User-Agent": "NovaFlow/1.0 (+https://github.com/lavanyhub/AI-Operations-Intelligence)", **headers}
    req = request.Request(url, data=json.dumps(body).encode(), headers=headers)
    with request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _ollama(messages, temperature, timeout):
    url = os.getenv("OLLAMA_URL", "http://localhost:11434/api/chat")
    body = {"model": model_name(), "stream": False,
            "options": {"temperature": temperature, "num_ctx": 8192}, "messages": messages}
    try:
        return _post(url, body, {"Content-Type": "application/json"}, timeout)["message"]["content"]
    except (error.URLError, TimeoutError, KeyError, ValueError) as exc:
        raise LLMError(f"Ollama at {url} did not answer: {exc}") from exc


def _openai(messages, temperature, timeout, tries=4):
    base = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
    key = os.getenv("LLM_API_KEY", "").strip()
    if not configured():
        raise LLMError("LLM_PROVIDER is openai but LLM_API_KEY or LLM_MODEL is not set.")
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
    body = {"model": model_name(), "messages": messages, "temperature": temperature}
    for attempt in range(tries):
        try:
            data = _post(base + "/chat/completions", body, headers, timeout)
            return data["choices"][0]["message"]["content"]
        except error.HTTPError as exc:
            if exc.code == 429 and attempt < tries - 1:          # rate limited: wait and retry
                wait = min(float(exc.headers.get("retry-after") or 20 * (attempt + 1)), 90)
                print(f"[llm] rate limited by the provider, waiting {wait:.0f} s", flush=True)
                time.sleep(wait)
                continue
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise LLMError(f"The model API answered {exc.code}: {detail}") from exc
        except (error.URLError, TimeoutError, KeyError, IndexError, ValueError) as exc:
            raise LLMError(f"The model API at {base} did not answer: {exc}") from exc
    raise LLMError("The model API kept rate limiting the request.")


# Some models write typographic look-alikes: non-breaking hyphens ("INC\u2011007"), narrow no-break
# spaces ("October\u202f1") and zero-width spaces. They read the same to a person but break every
# rule that looks for "INC-007" or "October 1", so they are turned into plain characters here.
PLAIN = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2212": "-",
                       "\u00a0": " ", "\u202f": " ", "\u2007": " ", "\u2009": " ", "\u200a": " ",
                       "\u2002": " ", "\u2003": " ", "\u200b": None, "\u2060": None, "\ufeff": None})


def plain(text):
    return text.translate(PLAIN)


def chat(messages, temperature=0, timeout=600):
    """messages: [{"role": "system"|"user"|"assistant", "content": "..."}]. Returns the reply text."""
    if provider() == "openai":
        return plain(_openai(messages, temperature, timeout))
    return plain(_ollama(messages, temperature, timeout))


if __name__ == "__main__":
    print("Model:", describe())
    print(chat([{"role": "user", "content": "Reply with the single word: ready"}]))
