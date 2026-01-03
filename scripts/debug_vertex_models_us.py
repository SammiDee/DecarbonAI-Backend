import sys
from pathlib import Path
import vertexai
from vertexai.generative_models import GenerativeModel

# Add project root to sys.path
sys.path.append(str(Path(__file__).resolve().parent.parent))

def check_models():
    project_id = "decarbonai-482414" 
    location = "us-central1"
    
    print(f"Checking {location} for project {project_id}...")
    try:
        vertexai.init(project=project_id, location=location)
        model = GenerativeModel("gemini-1.5-flash")
        response = model.generate_content("Ping")
        print(f"✅ SUCCESS on us-central1! Response: {response.text}")
    except Exception as e:
        print(f"❌ Failed on us-central1: {e}")

if __name__ == "__main__":
    check_models()
