"""Jobs enqueued under a fixed id, to fold a burst into one run, must keep
no result: ARQ refuses an id while its result lives (an hour by default), so
the next burst after a run would be dropped without a word."""

import pytest
from arq.worker import Function

from app.workers.scheduler import WorkerSettings


@pytest.mark.parametrize(
    "name",
    ["sync_meta_catalog_task", "decide_conversation_task", "publish_instagram_post_task"],
)
def test_a_job_that_folds_bursts_can_run_again_right_after(name: str) -> None:
    jobs = {f.name: f for f in WorkerSettings._functions() if isinstance(f, Function)}
    assert jobs[name].keep_result_s == 0


def test_what_runs_more_than_once_a_minute_has_no_fixed_id() -> None:
    """ARQ holds a cron's id for a minute after each run: with a fixed one, the
    runs in between would be skipped."""
    WorkerSettings.configure()
    often = [c for c in WorkerSettings.cron_jobs if isinstance(c.second, set)]
    assert often
    assert not [c.name for c in often if c.job_id]
