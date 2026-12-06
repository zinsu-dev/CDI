import jwt
from fastapi import APIRouter, Body, Depends, Header
from sqlalchemy.orm import Session

from app.auth.jwt_handler import JWT_ALGORITHM, JWT_SECRET, signJWT
from app.auth.security import hash_password, verify_password
from app.model import User, userLoginSchema, userSchema
from database import SessionLocal
from app.email_service import send_welcome_email


router = APIRouter()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/auth/signup", tags=["user"])
def user_signup(user: userSchema = Body(default=None), db: Session = Depends(get_db)):
    existing_user = db.query(User).filter(User.email == user.email).first()
    if existing_user:
        return {"error": "Email already registered"}

    new_user = User(
        fullname=user.fullname,
        email=user.email,
        password=hash_password(user.password),
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    send_welcome_email(new_user.email, new_user.fullname)
    return signJWT(new_user.email)


@router.post("/auth/login", tags=["user"])
def user_login(data: userLoginSchema = Body(default=None), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email).first()
    if user and verify_password(data.password, user.password):
        return signJWT(user.email)
    return {"error": "Invalid login details!"}


@router.get("/auth/user", tags=["user"])
def get_current_user(
    authorization: str = Header(None),
    db: Session = Depends(get_db),
):
    if not authorization:
        return {"error": "No token provided"}

    try:
        token = authorization.replace("Bearer ", "")
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_email = payload.get("userID")

        if not user_email:
            return {"error": "Invalid token"}

        user = db.query(User).filter(User.email == user_email).first()
        if not user:
            return {"error": "User not found"}

        return {
            "id": user.id,
            "email": user.email,
            "fullname": user.fullname,
        }
    except jwt.ExpiredSignatureError:
        return {"error": "Token expired"}
    except jwt.InvalidTokenError:
        return {"error": "Invalid token"}


@router.post("/auth/logout", tags=["user"])
def user_logout():
    return {"message": "Successfully logged out"}
