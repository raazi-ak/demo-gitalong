from mongoengine import connect, disconnect
from app.core.config import settings
from app.core.logger import logger

def connect_to_mongo():
    """Create database connection."""
    try:
        # MongoDB connection string
        mongo_url = settings.MONGODB_URL
        if not mongo_url:
            raise ValueError("MONGODB_URL environment variable not set")
        
        # Connect to MongoDB
        connect(
            db=settings.MONGODB_DATABASE,
            host=mongo_url,
            alias='default'
        )
        
        logger.info("Connected to MongoDB successfully")
        
    except Exception as e:
        logger.error(f"Error connecting to MongoDB: {e}")
        raise

def close_mongo_connection():
    """Close database connection."""
    try:
        disconnect()
        logger.info("Disconnected from MongoDB")
    except Exception as e:
        logger.error(f"Error disconnecting from MongoDB: {e}")