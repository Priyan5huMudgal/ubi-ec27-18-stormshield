from fastapi import FastAPI

app = FastAPI(title="StormShield API")


@app.get("/health")
def health_check():
    return {"status": "ok"}