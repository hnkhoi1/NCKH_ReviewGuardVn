"""Never let local tests write to a configured production database or bucket."""
import pytest

@pytest.fixture(autouse=True)
def isolate_cloud_environment(monkeypatch):
    for name in ['DATABASE_URL','STORAGE_BUCKET','APP_ACCESS_PASSWORD','APP_BASE_URL','DATA_ROOT','PORT']:
        monkeypatch.delenv(name,raising=False)
