import pytest

from app.api.wrapper_can import app as app_can
from app.api.wrapper_cat import app as app_cat
from app.api.wrapper_cv import app as app_cv


@pytest.fixture(autouse=True)
def _limpiar_overrides_de_wrappers():
    """Evita que el fichero servido por un test se filtre al siguiente."""
    yield
    for app in (app_cv, app_cat, app_can):
        app.dependency_overrides.clear()
