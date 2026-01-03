import sys
from pathlib import Path
import vertexai
from vertexai.generative_models import GenerativeModel

# Add project root to sys.path
sys.path.append(str(Path(__file__).resolve().parent.parent))

def check_models():
    project_id = "decarbonai-482414"
    
    # Prioritize Paris (west9) and Belgium (west1)
    regions = ["europe-west9", "europe-west1"]
    
    models_to_test = [
        "gemini-1.5-flash",
        "gemini-1.5-pro",
        "gemini-1.0-pro",
        "gemini-pro"
        # "gemini-2.0-flash-exp" # If available?
    ]
    
    print(f"🕵️‍♀️ Investigating Gemini availability for project {project_id}...\n")
    
    for region in regions:
        print(f"🌍 REGION: {region}")
        try:
            vertexai.init(project=project_id, location=region)
        except Exception as e:
            print(f"   ❌ Init failed: {e}")
            continue
            
        for model_name in models_to_test:
            print(f"   👉 Testing {model_name}...", end=" ")
            try:
                model = GenerativeModel(model_name)
                # Dry run generation
                response = model.generate_content("Ping")
                print(f"✅ WORKS! (Response len: {len(response.text)})")
            except Exception as e:
                # Extract 404/403 for cleaner output
                err_msg = str(e)
                if "404 Publisher Model" in err_msg:
                    print("❌ Not Found")
                elif "403" in err_msg:
                    print("❌ Permission Denied")
                else:
                    print(f"❌ Error: {e}")
        print("-" * 30)

if __name__ == "__main__":
    check_models()
