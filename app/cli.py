"""Administrative CLI: bootstrap, create-demo-user, reset-admin."""
import argparse
import secrets
from datetime import date, timedelta
from decimal import Decimal
from sqlalchemy import delete, select
from app.config import get_settings
from app.db import SessionLocal
from app.models import Account, Instrument, LoginSession, User
from app.security import hash_password, validate_password

INSTRUMENTS = [
    ('RELIANCE', 'Reliance Industries', 'EQUITY', 'INR', '2450', 1, True, None, None, None),
    ('TCS', 'Tata Consultancy Services', 'EQUITY', 'INR', '3900', 1, True, None, None, None),
    ('INFY', 'Infosys', 'EQUITY', 'INR', '1600', 1, True, None, None, None),
    ('HDFCBANK', 'HDFC Bank', 'EQUITY', 'INR', '1700', 1, True, None, None, None),
    ('ITC', 'ITC', 'EQUITY', 'INR', '450', 1, True, None, None, None),
    ('NIFTY-SIM-CALL', 'Illustrative index call option', 'OPTION', 'INR', '180', 1, False, 45, '24000', 'CALL'),
    ('NIFTY-SIM-FUT', 'Illustrative index future', 'FUTURE', 'INR', '24050', 1, False, 45, None, None),
    ('USDINR-SIM-FUT', 'Illustrative USD/INR currency future', 'CDS', 'INR', '84.25', 1, False, 45, None, None),
    ('EURINR-SPOT', 'Illustrative EUR/INR spot reference', 'CURRENCY', 'INR', '91.50', 1, False, None, None, None),
]

def bootstrap() -> None:
    s = get_settings()
    with SessionLocal() as db, db.begin():
        for symbol, name, segment, currency, price, lot, tradable, days, strike, right in INSTRUMENTS:
            if not db.get(Instrument, symbol):
                db.add(Instrument(symbol=symbol, name=name, segment=segment, currency=currency,
                    reference_price=Decimal(price), lot_size=lot, paper_tradable=tradable,
                    maturity_date=date.today() + timedelta(days=days) if days else None,
                    strike=Decimal(strike) if strike else None, option_right=right,
                    description='Synthetic reference price, not a market quote.' if tradable else
                    'Reference-only fictional contract. Lot, expiry and price are not exchange specifications. CDS means currency derivatives segment.'))
        if not db.scalar(select(User).where(User.email == s.bootstrap_admin_email.lower())):
            validate_password(s.bootstrap_admin_password)
            db.add(User(login_id='ADMIN', email=s.bootstrap_admin_email.lower(), full_name='Demo Administrator',
                        password_hash=hash_password(s.bootstrap_admin_password), role='admin',
                        is_active=True, must_change_password=False))
    print('Bootstrap complete. Existing passwords and balances were not changed.')

def create_demo_user(email: str) -> None:
    password = 'Demo-' + secrets.token_urlsafe(16) + '8aA'
    with SessionLocal() as db, db.begin():
        if db.scalar(select(User.id).where(User.email == email.lower())):
            raise SystemExit('That email already has an account.')
        user = User(login_id='GMT' + secrets.token_hex(5).upper(), email=email.lower(), full_name='Demo Trader',
                    password_hash=hash_password(password), role='user', is_active=True, must_change_password=False)
        db.add(user)
        db.flush()
        db.add(Account(user_id=user.id, cash=Decimal(get_settings().initial_paper_cash)))
    print('Optional CLI-created DEMO account (bypasses onboarding for developer testing only):')
    print('User ID:', user.login_id)
    print('Password:', password)

def reset_admin() -> None:
    s = get_settings()
    validate_password(s.bootstrap_admin_password)
    with SessionLocal() as db, db.begin():
        user = db.scalar(select(User).where(User.email == s.bootstrap_admin_email.lower(), User.role == 'admin').with_for_update())
        if not user:
            raise SystemExit('Administrator not found.')
        user.password_hash = hash_password(s.bootstrap_admin_password)
        db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    print('Administrator password reset from BOOTSTRAP_ADMIN_PASSWORD; all administrator sessions revoked.')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['bootstrap', 'create-demo-user', 'reset-admin'])
    parser.add_argument('--email', default='trader@example.com')
    args = parser.parse_args()
    if args.command == 'bootstrap':
        bootstrap()
    elif args.command == 'create-demo-user':
        create_demo_user(args.email)
    else:
        reset_admin()
