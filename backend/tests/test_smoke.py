import finrag


def test_version_is_str() -> None:
    assert isinstance(finrag.__version__, str)
