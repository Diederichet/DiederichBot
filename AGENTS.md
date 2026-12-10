# DiederichBot

- Use Python 3.11 or newer and install runtime dependencies from `requirements.txt` inside a virtual environment.
- Keep Discord commands in `functions/`, shared application code in `diederich/`, and host integration in `deploy/`.
- Preserve existing prefix commands and the curated JSON collections in `data/`.
- Version SQLite schema changes and test migration from the previous schema. Run `python -m unittest discover -s tests` before handing off a change.
- Keep credentials, runtime databases, logs, and backups out of Git. Do not install services, change host power settings, or connect a bot to Discord without the operator's authorization.
