"""Default language of the interface: the language of the operating system.

Used when the config file has no `language`.
"""

import locale
import logging
import os
import subprocess
import sys
from functools import lru_cache
from typing import Optional

logger = logging.getLogger(__name__)

LANGUAGES = ("uk", "en")

#: Used when the language of the system is not known (a server without a locale, for example)
FALLBACK_LANGUAGE = "en"


def _system_locale() -> Optional[str]:
    """Language of the system as the system names it ("uk_UA", "en-US", "C.UTF-8"), None when unknown."""
    if sys.platform == "win32":
        import ctypes

        return locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage())
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if os.environ.get(name):
            return os.environ[name]
    if sys.platform == "darwin":
        # A program opened from Finder has no LANG. The output is a list, one language in quotes per line
        output = subprocess.run(
            ["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True, timeout=5
        ).stdout
        languages = [line.strip(' ",') for line in output.splitlines() if line.strip() not in ("(", ")", "")]
        return languages[0] if languages else None
    return None


def language_of_locale(name: Optional[str]) -> str:
    """Language of the interface for a locale: Ukrainian for uk and ru, English for the others and when it is not known."""
    code = (name or "").replace("-", "_").split(".")[0].split("_")[0].lower()
    return "uk" if code in ("uk", "ru") else FALLBACK_LANGUAGE


@lru_cache(maxsize=1)
def default_language() -> str:
    """TESTUM_LANGUAGE when it is set, else the language of the system."""
    override = os.environ.get("TESTUM_LANGUAGE", "").strip().lower()
    if override in LANGUAGES:
        return override
    if override:
        logger.warning(f"TESTUM_LANGUAGE must be one of {', '.join(LANGUAGES)}, not {override!r}")
    try:
        return language_of_locale(_system_locale())
    except Exception as e:
        logger.warning(f"Could not read the language of the system: {e}")
        return FALLBACK_LANGUAGE
