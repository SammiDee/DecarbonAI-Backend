import logging
import os
from src.agents.ingestion import IngestionAgent
from src.core.config import settings

# Configure logging to see everything
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_single_file():
    file_path = "facture.png"
    print(f"--- Testing Ingestion for: {file_path} ---")
    
    agent = IngestionAgent(project_id=settings.PROJECT_ID, location=settings.LOCATION)
    
    try:
        results = agent.route_and_process(file_path)
        print("\n✅ Results:")
        print(results)
    except Exception as e:
        print(f"\n❌ FAILED: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_single_file()
