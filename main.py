from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import recommender, users

app = FastAPI(
    title="GitAlong Backend API",
    description="Backend API for GitAlong application",
    version="0.1.0",
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure this for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount routers
app.include_router(recommender.router, prefix="/api", tags=["recommendations"])
app.include_router(users.router, prefix="/api", tags=["users"])

@app.get("/")
def root():
    return {"message": "GitAlong backend running 🚀"}

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
