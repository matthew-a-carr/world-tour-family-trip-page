import urllib.request

import pytest


@pytest.fixture
def no_weather(monkeypatch):
    """The weather service fails. Other downloads still work: a test that runs alone may need a GeoNames file."""
    real = urllib.request.urlopen

    def urlopen(url, *a, **k):
        if getattr(url, "full_url", url).startswith("https://api.open-meteo.com/"):
            raise OSError("no weather in tests")
        return real(url, *a, **k)

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
