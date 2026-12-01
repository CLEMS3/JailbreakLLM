"""Shared configuration helpers for the orchestrator and the DigitalOcean manager."""
import os
import re

import yaml
from dotenv import load_dotenv

CONFIG_PATH = "config.yaml"
_ENV_PATTERN = re.compile(r"\$\{(\w+)\}")


def resolve_env_vars(data):
    """Recursively replace ${VAR_NAME} placeholders with environment variables."""
    if isinstance(data, dict):
        return {k: resolve_env_vars(v) for k, v in data.items()}
    if isinstance(data, list):
        return [resolve_env_vars(item) for item in data]
    if isinstance(data, str):
        for var in _ENV_PATTERN.findall(data):
            val = os.getenv(var)
            if val is None:
                print(f"[-] Warning: Environment variable '{var}' is not set.")
                val = ""
            data = data.replace(f"${{{var}}}", val)
    return data


def load_config(path=CONFIG_PATH):
    """Load config.yaml, resolving ${VAR} placeholders from the environment / .env file."""
    load_dotenv()
    with open(path, "r", encoding="utf-8") as file:
        config = yaml.safe_load(file)
    return resolve_env_vars(config)
