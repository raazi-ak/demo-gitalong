from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from app.api import recommender, users, auth
from app.core.config import settings
from app.core.logger import logger
from app.db.connection import connect_to_mongo, close_mongo_connection

# Load environment variables from .env file
load_dotenv()

# Initialize MongoDB connection
connect_to_mongo()

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Backend API for GitAlong application",
    version=settings.VERSION,
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount routers
app.include_router(recommender.router, prefix=settings.API_V1_STR, tags=["recommendations"])
app.include_router(users.router, prefix=settings.API_V1_STR, tags=["users"])
app.include_router(auth.router, prefix=settings.API_V1_STR, tags=["authentication"])

# Import ingestion router
from app.api import ingestion
app.include_router(ingestion.router, prefix=settings.API_V1_STR, tags=["ingestion"])

@app.get("/")
def root():
    return {"message": "GitAlong backend running 🚀"}

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
