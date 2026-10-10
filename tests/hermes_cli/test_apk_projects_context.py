from hermes_cli.web_routers.apk_projects import _context_thread
from hermes_constants import (
    get_hermes_home_override,
    reset_hermes_home_override,
    set_hermes_home_override,
)


def test_apk_worker_thread_inherits_hermes_home_context(tmp_path):
    observed: list[str | None] = []
    token = set_hermes_home_override(tmp_path)
    try:
        thread = _context_thread(
            lambda: observed.append(get_hermes_home_override()),
            args=(),
            name="apk-home-context-test",
        )
        thread.start()
    finally:
        reset_hermes_home_override(token)

    thread.join(timeout=5)
    assert not thread.is_alive()
    assert observed == [str(tmp_path)]
