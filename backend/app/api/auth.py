"""Authentication router: signup and login."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.login_rate_limit import login_attempt_limiter
from app.core.security import create_access_token, hash_password, verify_password
from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, SignupRequest, TokenResponse
from app.schemas.user import UserCreate, UserRead
from app.services import user_service

router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
)

# Used when the account does not exist, so the response time looks the same
# whether or not the email/username is registered.
_DUMMY_HASH = hash_password("timing-protection-dummy-password")


@router.get("/test")
async def auth_test():
    """Simple test endpoint to confirm this router is working."""
    return {"router": "auth", "status": "working"}


# These are plain "def" routes on purpose: password hashing is CPU-heavy and the
# database calls are blocking, so FastAPI runs them in a worker thread.
@router.post("/signup", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    """Creates a new account. The password is stored only as an Argon2 hash."""
    try:
        return user_service.create_user(
            db,
            UserCreate(
                email=payload.email,
                username=payload.username,
                password_hash=hash_password(payload.password),
            ),
        )
    except user_service.DuplicateUserError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except IntegrityError:
        # Two signups raced past the duplicate check; the database caught it.
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email or username is already registered.",
        )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Checks the credentials and returns an access token."""
    identifier = payload.identifier.strip()
    if "@" in identifier:
        user = user_service.get_user_by_email(db, identifier)
    else:
        user = user_service.get_user_by_username(db, identifier)

    client_ip = request.client.host if request.client else None
    retry_after = login_attempt_limiter.retry_after(
        client_ip,
        user.id if user else None,
        identifier,
    )
    if retry_after:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    stored_hash = user.password_hash if user else _DUMMY_HASH
    password_ok = verify_password(payload.password, stored_hash)

    if user is None or not password_ok or not user.is_active:
        login_attempt_limiter.record_failure(
            client_ip,
            user.id if user else None,
            identifier,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    login_attempt_limiter.clear_account(user.id)
    return TokenResponse(
        access_token=create_access_token(user.id),
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.get("/me", response_model=UserRead)
def read_current_user(current_user: User = Depends(get_current_user)):
    """Returns the logged-in user. Requires a valid Bearer token."""
    return current_user
