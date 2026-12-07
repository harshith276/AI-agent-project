from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
import jwt
from app.database import SessionLocal
from app.core.security import decode_token
from app.models.user import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl='/api/auth/login')

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def user_from_token(token, db):
    try:
        email = decode_token(token, 'access')['sub']
        user = db.get(User, int(email[5:])) if email.startswith('user:') and email[5:].isdigit() else None
        if user is not None:
            return user
    except jwt.InvalidTokenError:
        pass
    raise HTTPException(401, 'Could not validate credentials', headers={'WWW-Authenticate': 'Bearer'})

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    return user_from_token(token, db)
