"""csfoundry's pytest plugin: the --live and --record options for a project's tests.

pytest loads it in every project that installs csfoundry (pyproject.toml, entry point pytest11).
"""


def pytest_addoption(parser):
    """Add csfoundry's options to pytest."""
    group = parser.getgroup("csfoundry")
    group.addoption("--live", action="store_true", help="chat with the real agent and judge (needs CSFOUNDRY_LIVE=1)")
    group.addoption("--record", action="store_true", help="with --live: save each chat for later replays")
