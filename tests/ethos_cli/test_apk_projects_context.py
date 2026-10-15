from ethos_cli.web_routers.apk_projects import _context_thread
from ethos_constants import (
    get_ethos_home_override,
    reset_ethos_home_override,
    set_ethos_home_override,
)


def test_apk_worker_thread_inherits_ethos_home_context(tmp_path):
    observed: list[str | None] = []
    token = set_ethos_home_override(tmp_path)
    try:
        thread = _context_thread(
            lambda: observed.append(get_ethos_home_override()),
            args=(),
            name="apk-home-context-test",
        )
        thread.start()
    finally:
        reset_ethos_home_override(token)

    thread.join(timeout=5)
    assert not thread.is_alive()
    assert observed == [str(tmp_path)]
