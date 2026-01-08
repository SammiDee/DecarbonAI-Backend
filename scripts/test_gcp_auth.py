import google.auth
from google.cloud import aiplatform

# --- CONFIGURATION (Hardcoded for diagnostic) ---
PROJECT_ID = "decarbonaiv2"
LOCATION = "us-central1"

def diagnostic():
    print("--- DecarbonAI GCP Diagnostic (Self-Contained) ---")
    
    # 1. Check ADC
    print("\n[1] Checking Application Default Credentials (ADC)...")
    try:
        credentials, project = google.auth.default()
        print(f"  - ADC Default Project: {project}")
        print(f"  - ADC Credentials Type: {type(credentials).__name__}")
        
        # Check Quota Project
        quota_project = getattr(credentials, 'quota_project_id', None)
        print(f"  - Quota Project ID: {quota_project}")
        
        if quota_project != PROJECT_ID:
            print(f"  ⚠️  WARNING: Quota project ({quota_project}) does not match Target project ({PROJECT_ID}).")
            print(f"      This usually causes the 403 error you saw.")
        
    except Exception as e:
        print(f"  ❌ Error checking credentials: {e}")

    # 2. Try to initialize AI Platform
    print(f"\n[2] Attempting to initialize Vertex AI for project '{PROJECT_ID}'...")
    try:
        aiplatform.init(project=PROJECT_ID, location=LOCATION)
        print("  ✅ aiplatform.init() successful.")
        
        # try a simple list to check permissions
        print("  - Checking permissions by listing models (limit 1)...")
        models = aiplatform.Model.list(order_by="create_time desc")
        print(f"  ✅ Connection verified. Found {len(models)} models.")
        
    except Exception as e:
        print(f"\n  ❌ [CRITICAL ERROR] Failed to connect to Vertex AI: {e}")
        print("\n--- FIXES TO RUN ---")
        print(f"1. run: gcloud auth application-default login --project {PROJECT_ID}")
        print(f"2. run: gcloud services enable aiplatform.googleapis.com --project {PROJECT_ID}")

if __name__ == "__main__":
    diagnostic()
