"""Business constants (same values as in the Flask app.py)."""
from decimal import Decimal

MIN_PASSWORD = 8  # password rules: 8+ characters, at least one letter and one digit
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
RESET_TOKEN_MINUTES = 30
DEFAULT_MEMBER_BALANCE = Decimal("100.00")
DEFAULT_SESSION_PRICE = Decimal("10.00")
DEMO_PASSWORD = "1234"
CANCEL_DEADLINE_HOURS = 2  # members cannot cancel later than this many hours before the start
