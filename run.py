"""Launcher local e produção para o servidor MedLicita."""
import os
import uvicorn

if __name__ == "__main__":
    host = os.getenv("HOST", "0.0.0.0" if os.getenv("PORT") else "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    is_prod = os.getenv("ENV", "").lower() == "production" or bool(os.getenv("PORT"))
    uvicorn.run("app.main:app", host=host, port=port, reload=not is_prod)
