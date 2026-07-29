from slowapi import Limiter
from slowapi.util import get_remote_address

# Scoped only to /api/share/* (see app/routers/public_share.py) — that's the
# one unauthenticated-by-construction surface in the app, so it's the one
# surface worth rate-limiting against token enumeration/DoS.
limiter = Limiter(key_func=get_remote_address)
