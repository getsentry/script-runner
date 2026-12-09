from collections.abc import Iterator
from pathlib import Path

import pytest
import sentry_sdk
from sentry_sdk.types import Event, Hint

from script_runner.app import create_flask_app
from script_runner.approval_policy import AllowAll

CONFIG = """\
mode: region
groups:
  example:
    python_module: examples.scripts.example
region:
  name: s4s2
  configs: {}
authentication:
  method: no_auth
audit_logs:
  console:
sentry_dsn: https://public@sentry.invalid/1
"""


@pytest.fixture
def captured_events(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Event]]:
    """
    Keep events in memory instead of sending them, and undo the global
    SDK state that create_flask_app sets up.
    """
    events: list[Event] = []

    def capture(event: Event, hint: Hint) -> None:
        events.append(event)

    real_init = sentry_sdk.init

    def init(dsn: str) -> None:
        real_init(dsn=dsn, before_send=capture)

    monkeypatch.setattr(sentry_sdk, "init", init)
    yield events
    sentry_sdk.get_global_scope().remove_tag("region")
    sentry_sdk.get_client().close()


def test_region_events_are_tagged_with_region(
    tmp_path: Path, captured_events: list[Event]
) -> None:
    config_file = tmp_path / "config.yaml"
    config_file.write_text(CONFIG)

    create_flask_app(str(config_file), AllowAll(), None)
    with sentry_sdk.isolation_scope():
        sentry_sdk.capture_message("boom")

    assert [event.get("tags") for event in captured_events] == [{"region": "s4s2"}]
