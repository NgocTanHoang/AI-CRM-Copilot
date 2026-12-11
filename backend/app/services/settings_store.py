"""Read runtime preferences per request and replace the settings file atomically."""
import os
from tempfile import NamedTemporaryFile
from app.config import Config, Runtime


class SettingsStore:
    def __init__(self, config: Config):
        self.config = config
        self.path = config.db_path.with_name("runtime_settings.json")

    def load(self) -> Runtime:
        try:
            return Runtime.model_validate_json(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return Runtime(default_provider=self.config.primary_provider)

    def save(self, settings: Runtime) -> Runtime:
        with NamedTemporaryFile(dir=self.path.parent, delete=False, mode="w", encoding="utf-8") as file:
            file.write(settings.model_dump_json())
        try:
            os.replace(file.name, self.path)
        finally:
            if os.path.exists(file.name):
                os.unlink(file.name)
        return settings
