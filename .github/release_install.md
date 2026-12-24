## Встановлення

| Система | Файл |
|---|---|
| Windows, інсталятор (рекомендовано) | `testum-windows-setup.exe` |
| Windows, без встановлення | `testum-windows.exe.zip` |
| Linux (x86_64) | `testum-linux.zip` |
| macOS Intel | `testum-macos-intel.zip` |
| macOS Apple Silicon | `testum-macos-apple-silicon.zip` |

Python для цих файлів не потрібен. У Linux і macOS після розпакування дозвольте запуск: `chmod +x testum-linux`.

Через Python: `pip install testum=={VERSION}`

Windows Defender може помилково позначити програму як загрозу: так буває з програмами, зібраними PyInstaller. Файли збирає GitHub Actions із відкритого коду, перевірити їх можна на [VirusTotal](https://www.virustotal.com/).

Документація: `testum-documentation-uk.pdf` (українською), `testum-documentation-en.pdf` (English).
