"""Compatibility shim for the legacy single-agent CLI."""

import asyncio

from legacy.single_agent.app import *
from legacy.single_agent.app import main


if __name__ == "__main__":
    asyncio.run(main())
