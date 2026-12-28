from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from backend.live import router

app = FastAPI(docs_url=None, redoc_url=None)
app.include_router(router)


@app.get("/")
def home():
    return RedirectResponse("/live")
