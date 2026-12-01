#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FIX22 regression: default ONLINE model and one-time settings migration."""

import json
import tempfile
from pathlib import Path

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parents[1]))
from core.ai.openai_client import OpenAIClient
from core.config import Config, SettingsManager
from ui.panels.openai_panel import OpenAIPanel


def main() -> None:
    assert OpenAIPanel.DEFAULT_MODEL == "gpt-5.4-mini"
    assert OpenAIPanel.AVAILABLE_MODELS[0] == "gpt-5.4-mini"
    assert "gpt-5-mini" in OpenAIPanel.AVAILABLE_MODELS
    assert SettingsManager.DEFAULT["openai_model"] == "gpt-5.4-mini"
    assert OpenAIClient(api_key="x").model == "gpt-5.4-mini"

    old_settings_file = Config.SETTINGS_FILE
    try:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "settings.json"
            p.write_text(json.dumps({"openai_model": "gpt-5-mini"}), encoding="utf-8")
            Config.SETTINGS_FILE = p
            sm = SettingsManager()
            assert sm.get("openai_model") == "gpt-5.4-mini"
            assert sm.get("openai_default_model_revision") == 2

            # Po oznaczeniu migracji świadomy wybór starego modelu musi pozostać.
            p.write_text(json.dumps({
                "openai_model": "gpt-5-mini",
                "openai_default_model_revision": 2,
            }), encoding="utf-8")
            sm2 = SettingsManager()
            assert sm2.get("openai_model") == "gpt-5-mini"
    finally:
        Config.SETTINGS_FILE = old_settings_file

    print("FIX22 OPENAI DEFAULT MODEL: PASS")


if __name__ == "__main__":
    main()
