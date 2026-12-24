from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.mcp import oauth, server as mcp
from app.middleware.upload_progress import UploadProgressMiddleware

app = FastAPI(title="Commission Manager API", version="0.1.0", lifespan=mcp.lifespan)

app.add_middleware(UploadProgressMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count"],
)

app.include_router(api_router)
app.add_api_route(oauth.METADATA, oauth.metadata, methods=["GET"], include_in_schema=False)
app.add_route(oauth.PATH, mcp.Endpoint(), methods=["GET", "POST", "DELETE"])


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}
