"""Print fresh deployment values. Store them in the hosting provider, never in Git."""
import base64
import secrets
print('APP_SECRET=' + secrets.token_urlsafe(48))
print('FIELD_ENCRYPTION_KEY=' + base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())
print('BOOTSTRAP_ADMIN_PASSWORD=Admin-' + secrets.token_urlsafe(20) + '7aA')
