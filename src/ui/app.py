"""Gradio entrypoint — thin launcher. Layout in ui/shell.py, tabs in ui/tabs, handlers in ui/handlers."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.samples import samples_dir
from ui.handlers.shared import settings
from ui.head import MIC_CHECK_HEAD
from ui.shell import build_app
from ui.style import CUSTOM_CSS, build_theme
from utils.logs import configure_logging


def main():
    configure_logging(settings.log_level)
    build_app().queue().launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        theme=build_theme(),
        css=CUSTOM_CSS,
        allowed_paths=[str(samples_dir())],
        head=MIC_CHECK_HEAD,
    )


if __name__ == "__main__":
    main()
