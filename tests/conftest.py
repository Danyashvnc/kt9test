import os
from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def clean_env():
    """Восстановить окружение даже после упавшей проверки."""
    with patch.dict(os.environ):
        for key in ("KT9_MODE", "KT9_URL", "KT9_MISSING", "PYTHON_DOTENV_DISABLED"):
            os.environ.pop(key, None)
        yield


@pytest.fixture
def env_file(tmp_path):
    def write(text):
        file = tmp_path / ".env"
        file.write_text(text, encoding="utf-8")
        return file
    return write
