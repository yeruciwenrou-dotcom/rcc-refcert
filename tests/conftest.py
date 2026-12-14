from pathlib import Path

import pytest


@pytest.fixture
def failed_delivery(tmp_path, monkeypatch):
    """Simulate a writable parent disappearing after output preflight."""
    directory = tmp_path / "delivery-failure"
    mkdir = Path.mkdir

    def fail_selected(path, *args, **kwargs):
        if path == directory:
            raise OSError("simulated delivery failure")
        return mkdir(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", fail_selected)
    return directory
