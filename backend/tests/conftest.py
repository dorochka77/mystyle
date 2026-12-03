import os

# Тесты не видят настоящих ключей окружения разработчика: локальный прогон = CI.
_KEEP = ("VG_ENVIRONMENT", "VG_DATABASE_URL", "VG_INTEGRATION_")
for _name in [n for n in os.environ if n.startswith("VG_") and not n.startswith(_KEEP)]:
    del os.environ[_name]
os.environ.setdefault("VG_ENVIRONMENT", "test")
