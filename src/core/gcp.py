import logging
import vertexai
from google.cloud import storage
from src.core.config import settings

logger = logging.getLogger(__name__)

def init_gcp():
    """Initialize the Vertex AI SDK."""
    try:
        vertexai.init(project=settings.PROJECT_ID, location=settings.LOCATION)
        logger.info(f"Vertex AI initialized for project {settings.PROJECT_ID}")
    except Exception as e:
        logger.error(f"Failed to initialize Vertex AI: {e}")
        # We don't raise here to allow the app to start even if GCP creds are missing (for dev)

def get_storage_client() -> storage.Client:
    """Get an authenticated GCS client."""
    return storage.Client(project=settings.PROJECT_ID)

def upload_to_gcs(local_path: str, destination_blob_name: str) -> str:
    """
    Uploads a file to the configured GCS bucket.
    Returns the gs:// URI.
    """
    client = get_storage_client()
    bucket = client.bucket(settings.BUCKET_NAME)
    blob = bucket.blob(destination_blob_name)
    
    logger.info(f"Uploading {local_path} to gs://{settings.BUCKET_NAME}/{destination_blob_name}")
    blob.upload_from_filename(local_path)
    
    return f"gs://{settings.BUCKET_NAME}/{destination_blob_name}"

def read_from_gcs(gcs_uri: str) -> bytes:
    """Reads a file content from GCS given its gs:// URI."""
    client = get_storage_client()
    
    # Parse URI "gs://bucket/blob"
    path_parts = gcs_uri.replace("gs://", "").split("/")
    bucket_name = path_parts[0]
    blob_name = "/".join(path_parts[1:])
    
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_name)
    return blob.download_as_bytes()
