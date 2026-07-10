from pathlib import Path

from pydantic import BaseModel


class AppSettings(BaseModel):
    data_dir: Path = Path("data")
    uploads_dir: Path = Path("data/uploads")
    runs_dir: Path = Path("data/runs")
    artifacts_dir: Path = Path("data/artifacts")
    proposal_store_path: Path = Path("data/runs/process_intelligence_tool_proposals.json")


settings = AppSettings()
