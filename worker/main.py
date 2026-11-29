"""Worker entry point. Run from the project root with: arq worker.main.WorkerSettings"""

from typing import ClassVar

from arq.connections import RedisSettings

from common.config import get_settings
from worker.jobs import shutdown, startup, triage_issue

settings = get_settings()


class WorkerSettings:
    """The arq command reads this class to learn which jobs to run and how."""

    functions: ClassVar[list] = [triage_issue]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    on_startup = startup
    on_shutdown = shutdown
    max_tries = settings.job_max_tries
    job_timeout = settings.agent_timeout_s + 60
