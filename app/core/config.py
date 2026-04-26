from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseModel):
    app_name: str = "buena-context"
    version: str = "0.1.0"
    env: Literal["dev", "staging", "prod"] = "dev"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    data_dir: Path = Field(default=REPO_ROOT / "data")
    output_dir: Path = Field(default=REPO_ROOT / "output")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        app_name=os.getenv("APP_APP_NAME", "buena-context"),
        version=os.getenv("APP_VERSION", "0.1.0"),
        env=os.getenv("APP_ENV", "dev"),  # type: ignore[arg-type]
        log_level=os.getenv("APP_LOG_LEVEL", "INFO"),  # type: ignore[arg-type]
        data_dir=Path(os.getenv("APP_DATA_DIR", str(REPO_ROOT / "data"))),
        output_dir=Path(os.getenv("APP_OUTPUT_DIR", str(REPO_ROOT / "output"))),
    )
