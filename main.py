import uvicorn
import logging
import os

if __name__ == "__main__":
    # Ensure logs are visible
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    
    logger = logging.getLogger(__name__)
    logger.info("Starting DecarbonAI Backend Server...")
    
    # Run Uvicorn
    # reload=True is good for dev, can be toggled by env
    reload = os.getenv("ENV", "dev") == "dev"
    
    uvicorn.run(
        "src.api.app:app", 
        host="0.0.0.0", 
        port=8000, 
        reload=reload
    )
