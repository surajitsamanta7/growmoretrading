from datetime import date
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator
from app.security import validate_password

class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

class ApplicationIn(StrictModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field(min_length=7, max_length=30, pattern=r'^[+0-9 ()-]+$')
    message: str = Field(default='', max_length=1000)
    consent: Literal[True]

class LoginIn(StrictModel):
    identifier: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=False)

class TokenIn(StrictModel):
    token: str = Field(min_length=32, max_length=150)

class KYCIn(TokenIn):
    full_name: str = Field(min_length=2, max_length=120)
    date_of_birth: date
    address: str = Field(min_length=10, max_length=500)
    pan_demo_ref: Literal['DEMO-PAN-0000']
    aadhaar_demo_ref: Literal['DEMO-AADHAAR-0000']
    consent: Literal[True]
    @field_validator('date_of_birth')
    @classmethod
    def adult(cls, value):
        today = date.today()
        age = today.year - value.year - ((today.month, today.day) < (value.month, value.day))
        if not 18 <= age <= 120:
            raise ValueError('Use a fictional adult date of birth (18 to 120 years).')
        return value

class ActivateIn(TokenIn):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=False)
    login_id: str = Field(min_length=3, max_length=32)
    temporary_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)
    @field_validator('new_password')
    @classmethod
    def password_policy(cls, value):
        return validate_password(value)

class ResetRequestIn(StrictModel):
    email: EmailStr

class ResetPasswordIn(TokenIn):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=False)
    new_password: str = Field(min_length=12, max_length=128)
    @field_validator('new_password')
    @classmethod
    def password_policy(cls, value):
        return validate_password(value)

class ReviewIn(StrictModel):
    note: str = Field(default='', max_length=500)

class OrderIn(StrictModel):
    symbol: str = Field(min_length=1, max_length=40)
    side: Literal['BUY', 'SELL']
    order_type: Literal['MARKET', 'LIMIT', 'BOOK']
    quantity: int = Field(gt=0, le=100000, strict=True)
    limit_price: Decimal | None = Field(default=None, gt=0, le=10000000, decimal_places=2, allow_inf_nan=False)
    @model_validator(mode='after')
    def order_rules(self):
        if self.limit_price is not None:
            self.limit_price = self.limit_price.quantize(Decimal('0.01'))
        if self.order_type == 'LIMIT' and self.limit_price is None:
            raise ValueError('LIMIT orders require a limit price.')
        if self.order_type == 'MARKET' and self.limit_price is not None:
            raise ValueError('MARKET orders must not include a limit price.')
        return self

class AIIn(StrictModel):
    topic: Literal['market-order', 'limit-order', 'book-order', 'settlement', 'holdings', 'platform']
