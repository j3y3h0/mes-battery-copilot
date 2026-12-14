import copilot


def test_package_version() -> None:
    assert isinstance(copilot.__version__, str)
