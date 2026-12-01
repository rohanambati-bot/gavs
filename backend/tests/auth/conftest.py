import pytest

from tests.conftest import make_settings

PEPPER = "test-pepper-xxxxxxxxxxxxxxxx"


@pytest.fixture
def settings(tmp_path):
    return make_settings(tmp_path, pin_pepper=PEPPER)
