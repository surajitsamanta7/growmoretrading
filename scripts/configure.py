"""Create a local .env using only Python's standard library. No pip install needed."""
import base64
import os
from pathlib import Path
import secrets

root = Path(__file__).resolve().parents[1]
target = root / '.env'
if target.exists():
    raise SystemExit('.env already exists; it was NOT overwritten. Keep its encryption key for your existing database.')
password = 'Admin-' + secrets.token_urlsafe(20) + '7aA'
db_password = secrets.token_hex(24)
values = {'APP_SECRET': secrets.token_urlsafe(48),
          'FIELD_ENCRYPTION_KEY': base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
          'BOOTSTRAP_ADMIN_PASSWORD': password, 'POSTGRES_PASSWORD': db_password,
          'DATABASE_URL': f'postgresql+psycopg://gmt:{db_password}@localhost:5432/gmt'}
lines = []
for line in (root / '.env.example').read_text().splitlines():
    key = line.split('=', 1)[0]
    lines.append(key + '=' + values[key] if key in values else line)
# Exclusive creation also prevents accidental replacement by concurrent setup runs.
with target.open('x', encoding='utf-8', newline='\n') as file:
    file.write('\n'.join(lines) + '\n')
try:
    target.chmod(0o600)
except OSError:
    pass
(root / 'var').mkdir(exist_ok=True)
print('Created .env with unique local secrets. Do not upload this file.')
print('Administrator user ID: ADMIN')
print('Administrator password:', password)
print('The password is also in .env as BOOTSTRAP_ADMIN_PASSWORD.')
print('Start the full stack: docker compose up --build -d')
