import vertexai
from vertexai.language_models import TextGenerationModel
from vertexai.generative_models import GenerativeModel
import os

def test_models():
    project_id = os.getenv("GCP_PROJECT_ID", "decarbonai-482414")
    location = "us-central1"
    
    # Load env if needed (using dotenv if available, else relying on shell or simple read)
    # simple read for now since we are in a script
    if not os.getenv("GCP_PROJECT_ID"):
        try:
            from dotenv import load_dotenv
            load_dotenv()
            project_id = os.getenv("GCP_PROJECT_ID")
        except:
             pass
             
    print(f"🔬 Testing Access on {project_id} @ {location}")
    
    try:
        vertexai.init(project=project_id, location=location)
    except Exception as e:
        print(f"CRITICAL: Init failed: {e}")
        return

    # Test 1: Legacy PaLM (text-bison)
    print("\n--- Test 1: Legacy PaLM (text-bison) ---")
    try:
        model = TextGenerationModel.from_pretrained("text-bison")
        response = model.predict("Hello")
        print(f"✅ text-bison WORKS! Response: {response.text}")
    except Exception as e:
        print(f"❌ text-bison failed: {e}")

    # Test 2: Gemini Pro (older alias)
    print("\n--- Test 2: Gemini Pro (gemini-pro) ---")
    try:
        model = GenerativeModel("gemini-pro")
        response = model.generate_content("Hello")
        print(f"✅ gemini-pro WORKS! Response: {response.text}")
    except Exception as e:
        print(f"❌ gemini-pro failed: {e}")

    # Test 3: Gemini 1.5 Flash (legacy check)
    print("\n--- Test 3: Gemini 1.5 Flash (gemini-1.5-flash) ---")
    try:
        model = GenerativeModel("gemini-1.5-flash")
        response = model.generate_content("Hello")
        print(f"✅ gemini-1.5-flash WORKS! Response: {response.text}")
    except Exception as e:
        print(f"❌ gemini-1.5-flash failed: {e}")

    # Test 4: Gemini 2.0 Flash
    print("\n--- Test 4: Gemini 2.0 Flash (gemini-2.0-flash-001) ---")
    try:
        model = GenerativeModel("gemini-2.0-flash-001")
        response = model.generate_content("Hello")
        print(f"✅ gemini-2.0-flash-001 WORKS! Response: {response.text}")
    except Exception as e:
        print(f"❌ gemini-2.0-flash-001 failed: {e}")

    # Test 5: Gemini 2.5 Flash
    print("\n--- Test 5: Gemini 2.5 Flash (gemini-2.5-flash) ---")
    try:
        model = GenerativeModel("gemini-2.5-flash")
        response = model.generate_content("Hello")
        print(f"✅ gemini-2.5-flash WORKS! Response: {response.text}")
    except Exception as e:
        print(f"❌ gemini-2.5-flash failed: {e}")

if __name__ == "__main__":
    test_models()
