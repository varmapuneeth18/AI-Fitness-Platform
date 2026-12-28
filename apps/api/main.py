import os

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func
from sqlalchemy.orm import Session
import models, database, schemas, auth
from database import get_db
from routers import nutrition, workouts, coach, profile, progress

import bootstrap

# Create tables, apply migrations and seed the catalog (see bootstrap.py).
bootstrap.bootstrap()

app = FastAPI(title="Fitness Coach API")

app.include_router(nutrition.router)
app.include_router(workouts.router)
app.include_router(coach.router)
app.include_router(profile.router)
app.include_router(progress.router)

@app.get("/")
def read_root():
    return {"message": "Welcome to the Forge Fitness API", "docs": "/docs", "health": "/health"}

app.add_middleware(
    CORSMiddleware,
    # Comma-separated list, e.g. "https://forge.example.com,http://localhost:3000"
    allow_origins=[o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()],
    # Optional regex for preview deployments, e.g. r"https://forge-.*\.vercel\.app".
    # Not defaulted to every *.vercel.app: that would let any Vercel site call the API with credentials.
    allow_origin_regex=os.getenv("CORS_ORIGIN_REGEX") or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/register", response_model=schemas.Token)
def register(user: schemas.UserCreate, db: Session = Depends(get_db)):
    email = user.email.strip().lower()
    db_user = db.query(models.User).filter(func.lower(models.User.email) == email).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    hashed_password = auth.get_password_hash(user.password)
    db_user = models.User(email=email, hashed_password=hashed_password)
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    
    # Create profile placeholder
    profile = models.Profile(user_id=db_user.id, full_name=user.full_name)
    db.add(profile)
    db.commit()

    access_token = auth.create_access_token(data={"sub": email})
    return {"access_token": access_token, "token_type": "bearer"}

@app.post("/token", response_model=schemas.Token)
def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    # Case-insensitive so accounts registered before emails were lower-cased still log in.
    user = db.query(models.User).filter(func.lower(models.User.email) == form_data.username.strip().lower()).first()
    if not user or not auth.verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = auth.create_access_token(data={"sub": user.email})
    return {"access_token": access_token, "token_type": "bearer"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}
