
"""
Provider-independent LLM factory for the
Automotive Engineering Issue Investigation Agent.

Supported providers:
    1. Ollama (default, local)
    2. OpenAI (optional, cloud)
    3. Google Gemini (optional, cloud)
"""

import os
import math
import time
import json
import logging

from pathlib import Path
from dotenv import load_dotenv

from langchain_core.language_models.chat_models import (
    BaseChatModel
)

from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)


logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[1]

ENV_FILE = PROJECT_ROOT / ".env"

SUPPORTED_PROVIDERS = {
    "ollama",
    "openai",
    "gemini"
}


# ==========================================
# 1. CONFIGURATION UTILITIES
# ==========================================

def load_configuration():

    load_dotenv(
        dotenv_path=ENV_FILE,
        override=False
    )


def get_required_env(name: str) -> str:

    value = os.getenv(name, "").strip()

    if not value:
        raise ValueError(
            f"Missing required configuration: {name}"
        )

    return value


def get_boolean_env(
    name: str,
    default: bool = False
) -> bool:

    value = os.getenv(
        name,
        str(default)
    ).strip().lower()

    if value in {"true", "1", "yes"}:
        return True

    if value in {"false", "0", "no"}:
        return False

    raise ValueError(
        f"Invalid boolean configuration: {name}"
    )


def get_common_config() -> dict:

    config = {
        "temperature": float(
            os.getenv("LLM_TEMPERATURE", "0.0")
        ),
        "max_tokens": int(
            os.getenv("LLM_MAX_TOKENS", "1000")
        ),
        "timeout": float(
            os.getenv("LLM_TIMEOUT", "300")
        ),
        "max_retries": int(
            os.getenv("LLM_MAX_RETRIES", "2")
        )
    }

    temperature = config["temperature"]

    if (
        not math.isfinite(temperature)
        or not 0 <= temperature <= 2
    ):
        raise ValueError("Invalid temperature")

    if config["max_tokens"] <= 0:
        raise ValueError(
            "Maximum output tokens must be positive"
        )

    if (
        not math.isfinite(config["timeout"])
        or config["timeout"] <= 0
    ):
        raise ValueError("Invalid timeout")

    if config["max_retries"] < 0:
        raise ValueError("Invalid retry count")

    return config


# ==========================================
# 2. OLLAMA PROVIDER
# ==========================================

def create_ollama(config: dict) -> BaseChatModel:

    # Lazy import: load only when selected.

    from langchain_ollama import ChatOllama

    model = os.getenv(
        "OLLAMA_MODEL",
        "qwen2.5:7b"
    ).strip()

    base_url = os.getenv(
        "OLLAMA_BASE_URL",
        "http://127.0.0.1:11434"
    ).strip().rstrip("/")

    num_ctx = int(
        os.getenv("OLLAMA_NUM_CTX", "8192")
    )

    keep_alive = os.getenv(
        "OLLAMA_KEEP_ALIVE", "5m"
    )

    # Restrict inference to local endpoints.

    allowed_endpoints = {
        "http://127.0.0.1:11434",
        "http://localhost:11434"
    }

    if base_url not in allowed_endpoints:
        raise ValueError(
            "Only local Ollama endpoints are allowed"
        )

    # Approved local models.

    allowed_models = {
        "qwen2.5:3b",
        "qwen2.5:7b",
        "qwen2.5:14b",
        "llama3.1:8b",
        "llama3.2:3b"
    }

    if model not in allowed_models:
        raise ValueError(
            f"Ollama model not approved: {model}"
        )

    if num_ctx <= config["max_tokens"]:
        raise ValueError(
            "Context window must exceed "
            "maximum output tokens"
        )

    llm = ChatOllama(
        model=model,
        base_url=base_url,
        temperature=config["temperature"],
        num_ctx=num_ctx,
        num_predict=config["max_tokens"],
        keep_alive=keep_alive,
        client_kwargs={
            "timeout": config["timeout"],
            "trust_env": False
        }
    )

    logger.info("Ollama model: %s", model)
    logger.info("Ollama endpoint: %s", base_url)
    logger.info("Context window: %d", num_ctx)

    return llm


# ==========================================
# 3. OPENAI PROVIDER
# ==========================================

def create_openai(config: dict) -> BaseChatModel:

    from langchain_openai import ChatOpenAI

    api_key = get_required_env(
        "OPENAI_API_KEY"
    )

    model = os.getenv(
        "OPENAI_MODEL",
        "gpt-4.1-mini"
    ).strip()

    return ChatOpenAI(
        model=model,
        api_key=api_key,
        temperature=config["temperature"],
        max_tokens=config["max_tokens"],
        timeout=config["timeout"],
        max_retries=config["max_retries"]
    )


# ==========================================
# 4. GEMINI PROVIDER
# ==========================================

def create_gemini(config: dict) -> BaseChatModel:

    from langchain_google_genai import (
        ChatGoogleGenerativeAI
    )

    api_key = get_required_env(
        "GOOGLE_API_KEY"
    )

    model = os.getenv(
        "GEMINI_MODEL",
        "gemini-2.5-flash"
    ).strip()

    return ChatGoogleGenerativeAI(
        model=model,
        google_api_key=api_key,
        temperature=config["temperature"],
        max_output_tokens=config["max_tokens"],
        timeout=config["timeout"],
        max_retries=config["max_retries"]
    )


# ==========================================
# 5. GENERIC LLM FACTORY
# ==========================================

def create_llm(
    provider: str | None = None
) -> BaseChatModel:

    load_configuration()

    provider = (
        provider
        or os.getenv("LLM_PROVIDER", "ollama")
    ).strip().lower()

    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(
            f"Unsupported LLM provider: {provider}"
        )

    # Explicit authorization for cloud inference.

    if provider != "ollama":

        if not get_boolean_env(
            "ALLOW_CLOUD_LLM",
            default=False
        ):
            raise PermissionError(
                "Cloud inference is disabled. "
                "Set ALLOW_CLOUD_LLM=true "
                "to enable it explicitly."
            )

    config = get_common_config()

    # Provider factory registry.

    factories = {
        "ollama": create_ollama,
        "openai": create_openai,
        "gemini": create_gemini
    }

    try:

        llm = factories[provider](config)

    except ImportError as error:

        packages = {
            "ollama": "langchain-ollama",
            "openai": "langchain-openai",
            "gemini": "langchain-google-genai"
        }

        raise ImportError(
            f"Unable to load {provider} integration. "
            f"Check package: {packages[provider]}"
        ) from error

    logger.info("LLM provider: %s", provider)

    logger.info(
        "LLM implementation: %s",
        type(llm).__name__
    )

    logger.info(
        "Temperature: %.2f",
        config["temperature"]
    )

    logger.info(
        "Maximum output tokens: %d",
        config["max_tokens"]
    )

    return llm


# ==========================================
# 6. NORMALIZE RESPONSE METADATA
# ==========================================

def get_llm_metadata(llm, response) -> dict:

    metadata = response.response_metadata or {}

    usage = response.usage_metadata or {}

    provider_mapping = {
        "ChatOllama": "ollama",
        "ChatOpenAI": "openai",
        "ChatGoogleGenerativeAI": "gemini"
    }

    provider = provider_mapping.get(
        type(llm).__name__,
        "unknown"
    )

    model = (
        metadata.get("model_name")
        or metadata.get("model")
        or getattr(llm, "model_name", None)
        or getattr(llm, "model", None)
    )

    finish_reason = (
        metadata.get("finish_reason")
        or metadata.get("done_reason")
    )

    if finish_reason is not None:

        finish_reason = str(
            finish_reason
        ).lower()

    result = {
        "provider": provider,
        "model": model,
        "finish_reason": finish_reason,
        "token_usage": {
            "input_tokens": usage.get(
                "input_tokens"
            ),
            "output_tokens": usage.get(
                "output_tokens"
            ),
            "total_tokens": usage.get(
                "total_tokens"
            )
        },
        "provider_statistics": {}
    }

    # Ollama-specific performance metrics.

    if provider == "ollama":

        eval_count = metadata.get(
            "eval_count"
        ) or 0

        eval_duration = metadata.get(
            "eval_duration"
        ) or 0

        tokens_per_second = None

        if eval_count and eval_duration > 0:

            tokens_per_second = (
                eval_count /
                (eval_duration / 1e9)
            )

        result["provider_statistics"] = {
            "load_duration_ns": metadata.get(
                "load_duration"
            ),
            "prompt_eval_count": metadata.get(
                "prompt_eval_count"
            ),
            "prompt_eval_duration_ns": metadata.get(
                "prompt_eval_duration"
            ),
            "eval_count": eval_count,
            "eval_duration_ns": eval_duration,
            "total_duration_ns": metadata.get(
                "total_duration"
            ),
            "tokens_per_second": tokens_per_second
        }

    return result


# ==========================================
# 7. CONNECTION TEST
# ==========================================

def main():

    logging.basicConfig(level=logging.INFO)

    print("Initializing configured LLM...")

    llm = create_llm()

    messages = [

        SystemMessage(
            content=(
                "You are an automotive engineering "
                "assistant."
            )
        ),

        HumanMessage(
            content=(
                "Reply with exactly: "
                "LLM connection successful."
            )
        )
    ]

    start_time = time.perf_counter()

    response = llm.invoke(messages)

    latency_ms = (
        time.perf_counter() - start_time
    ) * 1000

    result = get_llm_metadata(
        llm,
        response
    )

    print("\nLLM CONNECTION TEST")
    print("=" * 70)

    print(
        "Response type:",
        type(response).__name__
    )

    print("Response:", response.content)

    print(
        f"Latency: {latency_ms:.2f} ms"
    )

    print("\nLLM METADATA")

    print(
        json.dumps(
            result,
            indent=4,
            default=str
        )
    )


if __name__ == "__main__":
    main()
