from django.apps import AppConfig


class ReordersConfig(AppConfig):
    name = "apps.reorders"
    verbose_name = "Auto-reorder"

    def ready(self):
        from . import signals  # noqa: F401
