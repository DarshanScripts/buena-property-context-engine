from __future__ import annotations

from pathlib import Path
from typing import Annotated

import anyio
from fastapi import Depends

from app.core.config import Settings, get_settings
from app.schemas.buildings import BuildingId


class BuildingMemoryService:
    """Loads building markdown for a canonical building id."""

    def __init__(self, output_dir: Path) -> None:
        self._output_dir = output_dir

    def _path(self, building_id: BuildingId) -> Path:
        return self._output_dir / f"{building_id}.md"

    async def load(self, building_id: BuildingId) -> str | None:
        path = self._path(building_id)
        if not await anyio.Path(path).is_file():
            return None
        return await anyio.Path(path).read_text(encoding="utf-8")


def get_building_memory_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> BuildingMemoryService:
    return BuildingMemoryService(output_dir=settings.output_dir)
