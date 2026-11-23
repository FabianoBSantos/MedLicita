"""Entrypoint serverless FastAPI para deploy na Vercel."""
from app.database import init_db
from app.main import app

init_db()
