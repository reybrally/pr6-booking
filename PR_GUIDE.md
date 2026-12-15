# Ветки и проверка

- `feature/domain-rules`: правила и Unit-тесты.
- `feature/http-storage`: API, SQLite, уведомления и остальные тесты.

Слияние через merge commit, без squash. Коммиты и журналы TDD указаны в README.

```bash
python3 -m unittest discover -v
python3 -m booking --db booking.sqlite3 --port 8000
```
