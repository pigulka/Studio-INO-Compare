#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""StudioINOcompare – tools.autosave."""

import os
import json
import hashlib
from typing import Tuple, Optional
from datetime import datetime

from core.logger import logger

from core.config import Config

class AutoSaveManager:
    def __init__(self, editor):
        self.editor = editor
        self.enabled = False
        self.interval = Config.AUTOSAVE_INTERVAL_MS
        self.autosave_dir = Config.AUTOSAVE_DIR
        self.autosave_dir.mkdir(exist_ok=True)
        self._job = None
        logger.info("AutoSave Manager zainicjalizowany")
       
    def start(self) -> None:
        if self.enabled:
            self._schedule_save()
           
    def stop(self) -> None:
        if self._job:
            self.editor.after_cancel(self._job)
            self._job = None
           
    def _schedule_save(self) -> None:
        if self._job:
            self.editor.after_cancel(self._job)
        self._job = self.editor.after(self.interval, self._autosave)
       
    def _autosave(self) -> None:
        try:
            items = []

            if hasattr(self.editor, "get_all_modified_content") and callable(self.editor.get_all_modified_content):
                items = self.editor.get_all_modified_content()
            else:
                try:
                    content = self.editor.get_content()
                    if content and content.strip():
                        items = [("", content)]
                except Exception:
                    items = []

            if not items:
                self._schedule_save()
                return

            for path, content in items:
                try:
                    self._save_tab(path, content)
                except Exception as e:
                    logger.error(f"AutoSave tab error: {e}")

            self._cleanup_old_saves()
            logger.debug(f"Autosave OK ({len(items)} tabów)")

        except Exception as e:
            logger.error(f"Błąd autosave: {e}")

        finally:
            self._schedule_save()
           
    def _save_tab(self, path: str, content: str) -> None:
        try:
            autosave_dir = Config.APP_DIR / "autosave"
            autosave_dir.mkdir(parents=True, exist_ok=True)

            path = str(path or "")
            content = str(content or "")

            if not content.strip():
                return

            if path:
                safe_id = hashlib.sha1(path.encode("utf-8", errors="ignore")).hexdigest()[:16]
                name = os.path.basename(path)
                fname = f"{safe_id}__{name}.autosave"
            else:
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                fname = f"NEW__{ts}.autosave"

            fpath = autosave_dir / fname

            payload = {
                "time": datetime.now().isoformat(timespec="seconds"),
                "path": path,
                "content": content
            }

            with open(fpath, "w", encoding="utf-8", errors="replace") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)

        except Exception as e:
            logger.error(f"Błąd zapisu autosave: {e}")
            raise
           
    def _cleanup_old_saves(self) -> None:
        try:
            saves = sorted(self.autosave_dir.glob("*.autosave"))
            if len(saves) > Config.MAX_AUTOSAVE_FILES:
                for old_save in saves[:-Config.MAX_AUTOSAVE_FILES]:
                    old_save.unlink()
                    logger.debug(f"Usunięto stary autosave: {old_save}")
        except Exception as e:
            logger.error(f"Błąd czyszczenia autosave: {e}")
           
    def recover_latest(self) -> Optional[Tuple[str, str]]:
        try:
            saves = sorted(self.autosave_dir.glob("*.autosave"),
                          key=lambda p: p.stat().st_mtime, reverse=True)
            if saves:
                latest = saves[0]
                with open(latest, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                content = data.get('content', '')
                logger.info(f"Odzyskano autosave z {latest}")
                return str(latest), content
        except Exception as e:
            logger.error(f"Błąd odzyskiwania autosave: {e}")
        return None


# ============================================================================
# KOMPONENTY UI (bez zmian)
# ============================================================================