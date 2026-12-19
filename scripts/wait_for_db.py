import time
from sqlalchemy import text
from app.db import engine
for attempt in range(12):
    try:
        with engine.connect() as connection:
            connection.execute(text('SELECT 1'))
        print('Database is reachable.')
        break
    except Exception as exc:
        print(f'Database connection not ready (attempt {attempt + 1}/12; {type(exc).__name__}).')
        if attempt == 11:
            raise SystemExit('Database not reachable. Check DATABASE_URL and network access; no credentials were logged.')
        time.sleep(min(attempt + 1, 5))
