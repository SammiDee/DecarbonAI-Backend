"""
Model Context Protocol (MCP) data source abstraction.

This module provides an abstract interface for data sources, enabling:
- Decoupling from local file I/O
- Future integration with Google Drive, ERPs, GCS
- Consistent resource listing and reading patterns

Multi-tenant Architecture Note:
    The GCSMCPProvider is designed to be instantiated per-request with a
    scoped bucket/prefix, ensuring tenant data isolation at the storage layer.
"""
import io
import logging
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import List, Optional, BinaryIO

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


# --- MCP Resource Model ---

class MCPResource(BaseModel):
    """
    Represents a data resource discoverable via MCP.

    Attributes:
        uri: Unique identifier (file path, GCS URI, Drive ID, etc.)
        name: Human-readable resource name.
        mime_type: MIME type of the resource content.
        size_bytes: Optional size in bytes.
    """
    uri: str = Field(description="Resource identifier")
    name: str = Field(description="Human-readable name")
    mime_type: str = Field(description="MIME type (e.g., 'text/csv', 'application/pdf')")
    size_bytes: Optional[int] = Field(default=None, description="Size in bytes")

    @property
    def extension(self) -> str:
        """Extract file extension from URI."""
        return Path(self.uri).suffix.lower()


# --- MIME Type Mapping ---

EXTENSION_MIME_MAP = {
    '.csv': 'text/csv',
    '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    '.xls': 'application/vnd.ms-excel',
    '.pdf': 'application/pdf',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
    '.json': 'application/json',
}

TABULAR_MIME_TYPES = {
    'text/csv',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    'application/vnd.ms-excel',
}

DOCUMENT_MIME_TYPES = {
    'application/pdf',
    'image/jpeg',
    'image/png',
}


def get_mime_type(path: str) -> str:
    """Determine MIME type from file extension."""
    ext = Path(path).suffix.lower()
    return EXTENSION_MIME_MAP.get(ext, 'application/octet-stream')


# --- Abstract MCP Provider ---

class MCPProvider(ABC):
    """
    Abstract base class for MCP data providers.

    Implementations provide access to different data sources
    (local files, GCS, Google Drive, ERPs) through a unified interface.
    """

    @abstractmethod
    def list_resources(self, path: str = "/") -> List[MCPResource]:
        """
        List available resources at the given path.

        Args:
            path: Directory or container path to list.

        Returns:
            List of MCPResource objects.
        """
        pass

    @abstractmethod
    def read_resource(self, uri: str) -> BinaryIO:
        """
        Read resource content as a binary stream.

        Args:
            uri: Resource identifier.

        Returns:
            Binary file-like object (seeked to position 0).

        Raises:
            FileNotFoundError: If resource doesn't exist.
        """
        pass

    @abstractmethod
    def exists(self, uri: str) -> bool:
        """Check if a resource exists."""
        pass

    def get_resource_info(self, uri: str) -> Optional[MCPResource]:
        """
        Get metadata for a single resource.

        Args:
            uri: Resource identifier.

        Returns:
            MCPResource or None if not found.
        """
        if not self.exists(uri):
            return None

        name = Path(uri).name
        mime_type = get_mime_type(uri)

        return MCPResource(
            uri=uri,
            name=name,
            mime_type=mime_type,
            size_bytes=None  # Override in implementations
        )


# --- Local File System Provider ---

class LocalFileMCPProvider(MCPProvider):
    """
    MCP provider for local filesystem access.

    This is the default provider for POC/development,
    mimicking the MCP interface while accessing local files.
    """

    def __init__(self, base_path: Optional[str] = None):
        """
        Initialize with optional base path restriction.

        Args:
            base_path: If set, all operations are relative to this path.
        """
        self.base_path = Path(base_path) if base_path else None
        logger.info(f"LocalFileMCPProvider initialized with base: {self.base_path}")

    def _resolve_path(self, uri: str) -> Path:
        """Resolve a URI to an absolute path."""
        path = Path(uri)

        if self.base_path and not path.is_absolute():
            path = self.base_path / path

        return path.resolve()

    def list_resources(self, path: str = "/") -> List[MCPResource]:
        """List files in a directory."""
        dir_path = self._resolve_path(path)

        if not dir_path.exists():
            logger.warning(f"Directory not found: {dir_path}")
            return []

        if not dir_path.is_dir():
            logger.warning(f"Path is not a directory: {dir_path}")
            return []

        resources = []
        for item in dir_path.iterdir():
            if item.is_file():
                resources.append(MCPResource(
                    uri=str(item),
                    name=item.name,
                    mime_type=get_mime_type(str(item)),
                    size_bytes=item.stat().st_size
                ))

        logger.info(f"Listed {len(resources)} resources in {dir_path}")
        return resources

    def read_resource(self, uri: str) -> BinaryIO:
        """Read a file and return as binary stream."""
        file_path = self._resolve_path(uri)

        if not file_path.exists():
            raise FileNotFoundError(f"Resource not found: {uri}")

        if not file_path.is_file():
            raise ValueError(f"Not a file: {uri}")

        logger.debug(f"Reading resource: {file_path}")
        return open(file_path, 'rb')

    def exists(self, uri: str) -> bool:
        """Check if file exists."""
        return self._resolve_path(uri).exists()

    def get_resource_info(self, uri: str) -> Optional[MCPResource]:
        """Get file metadata."""
        file_path = self._resolve_path(uri)

        if not file_path.exists():
            return None

        return MCPResource(
            uri=str(file_path),
            name=file_path.name,
            mime_type=get_mime_type(str(file_path)),
            size_bytes=file_path.stat().st_size if file_path.is_file() else None
        )


# --- Google Cloud Storage Provider ---

class GCSMCPProvider(MCPProvider):
    """
    Production MCP provider backed by Google Cloud Storage.

    Streams blob content directly into an in-memory ``io.BytesIO`` buffer,
    making it safe for serverless / container deployments where no local disk
    is guaranteed.

    Authentication relies on Application Default Credentials (ADC); no service
    account key file is required when running on GCP (Cloud Run, GKE, etc.).

    Attributes:
        bucket_name: GCS bucket that this provider is scoped to.
        project: GCP project ID. Falls back to the ADC-inferred project.
        location: GCP region for logging/audit context (default: europe-west1).
        _client: Underlying ``google.cloud.storage.Client`` instance.
        _bucket: ``google.cloud.storage.Bucket`` handle for blob operations.

    Example:
        >>> provider = GCSMCPProvider(bucket_name="decarbonai-proofs")
        >>> resources = provider.list_resources("acme/bouttemy/invoices/")
        >>> stream = provider.read_resource("gs://decarbonai-proofs/acme/bouttemy/invoice.pdf")
    """

    # Default EU region compliant with GDPR cloud sovereignty requirements.
    DEFAULT_LOCATION: str = "europe-west1"

    def __init__(
        self,
        bucket_name: str,
        project: Optional[str] = None,
        location: Optional[str] = None,
    ) -> None:
        """
        Initialize the GCS provider.

        Args:
            bucket_name: Name of the GCS bucket to operate on.
            project: GCP project ID. If None, inferred from ADC environment.
            location: GCP region for audit logging. Defaults to ``europe-west1``
                      to comply with GDPR / European cloud sovereignty policy.

        Raises:
            google.auth.exceptions.DefaultCredentialsError: If ADC is not
                configured (no GOOGLE_APPLICATION_CREDENTIALS env var or gcloud
                login).
        """
        # Lazy import avoids hard dependency for local/test environments that
        # mock the client but don't have the SDK installed.
        try:
            from google.cloud import storage as gcs
        except ImportError as exc:
            raise ImportError(
                "google-cloud-storage is required for GCSMCPProvider. "
                "Run: uv add google-cloud-storage"
            ) from exc

        self.bucket_name: str = bucket_name
        self.project: Optional[str] = project
        self.location: str = location or self.DEFAULT_LOCATION

        # Initialise client — uses ADC by default (no credentials_path needed).
        self._client = gcs.Client(project=self.project)
        self._bucket = self._client.bucket(self.bucket_name)

        logger.info(
            "GCSMCPProvider initialised — bucket=%s project=%s location=%s",
            self.bucket_name,
            self.project or "<ADC inferred>",
            self.location,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _blob_name_from_uri(self, uri: str) -> str:
        """
        Parse a GCS URI or bare blob name into a blob name string.

        Supports both formats:
        - ``gs://bucket-name/path/to/blob``
        - ``path/to/blob``  (treated as relative to this provider's bucket)

        Args:
            uri: Resource identifier.

        Returns:
            Blob name (path within the bucket).
        """
        if uri.startswith("gs://"):
            # Strip the scheme and bucket prefix
            without_scheme = uri[len("gs://"):]
            # Split on first '/' to separate bucket from blob path
            parts = without_scheme.split("/", 1)
            if len(parts) != 2:
                raise ValueError(
                    f"Invalid GCS URI (no blob path): {uri!r}"
                )
            parsed_bucket, blob_name = parts
            if parsed_bucket != self.bucket_name:
                raise ValueError(
                    f"URI bucket {parsed_bucket!r} does not match provider "
                    f"bucket {self.bucket_name!r}"
                )
            return blob_name
        # Treat as an already-parsed blob name
        return uri.lstrip("/")

    # ------------------------------------------------------------------
    # MCPProvider interface
    # ------------------------------------------------------------------

    def list_resources(self, path: str = "") -> List[MCPResource]:
        """
        List blobs in the bucket that share the given prefix.

        Args:
            path: Blob name prefix (e.g. ``"tenant_a/client_b/invoices/"``).
                  Pass an empty string or ``"/"`` to list all blobs.

        Returns:
            List of :class:`MCPResource` objects, one per matching blob.
            Directory-like pseudo-entries (blobs ending in ``/``) are skipped.
        """
        # Normalise the path: strip leading slash, treat "/" as empty prefix
        prefix = path.lstrip("/") if path != "/" else ""

        logger.debug("GCS list_resources — bucket=%s prefix=%r", self.bucket_name, prefix)

        resources: List[MCPResource] = []
        try:
            blobs = self._client.list_blobs(self.bucket_name, prefix=prefix)
            for blob in blobs:
                # Skip directory pseudo-entries
                if blob.name.endswith("/"):
                    continue

                resources.append(MCPResource(
                    uri=f"gs://{self.bucket_name}/{blob.name}",
                    name=blob.name.split("/")[-1],  # filename component only
                    mime_type=get_mime_type(blob.name),
                    size_bytes=blob.size,
                ))
        except Exception as exc:
            logger.error(
                "GCS list_resources failed — bucket=%s prefix=%r error=%s",
                self.bucket_name, prefix, exc,
            )
            raise

        logger.info(
            "GCS list_resources — found %d blobs under prefix %r",
            len(resources), prefix,
        )
        return resources

    def read_resource(self, uri: str) -> io.BytesIO:
        """
        Stream a GCS blob into an in-memory buffer and return it.

        The blob is downloaded using ``download_to_file`` which streams the
        content in chunks, avoiding loading the entire object into a single
        bytes object. The returned ``BytesIO`` is seeked to position 0 so
        callers can read it immediately.

        Args:
            uri: GCS URI (``gs://bucket/path``) or bare blob name.

        Returns:
            ``io.BytesIO`` buffer containing the blob's raw bytes, seeked
            to position 0.

        Raises:
            FileNotFoundError: If the blob does not exist in the bucket.
            google.cloud.exceptions.GoogleCloudError: On any GCS API error.
        """
        blob_name = self._blob_name_from_uri(uri)
        blob = self._bucket.blob(blob_name)

        if not blob.exists():
            raise FileNotFoundError(
                f"GCS blob not found: gs://{self.bucket_name}/{blob_name}"
            )

        buffer = io.BytesIO()
        try:
            blob.download_to_file(buffer)
        except Exception as exc:
            logger.error(
                "GCS read_resource failed — uri=%r error=%s", uri, exc
            )
            raise

        # Reset position so the caller can read from the beginning
        buffer.seek(0)

        logger.debug(
            "GCS read_resource — downloaded %d bytes from gs://%s/%s",
            buffer.getbuffer().nbytes, self.bucket_name, blob_name,
        )
        return buffer

    def exists(self, uri: str) -> bool:
        """
        Check whether a blob exists in the bucket.

        Args:
            uri: GCS URI (``gs://bucket/path``) or bare blob name.

        Returns:
            ``True`` if the blob exists, ``False`` otherwise.
        """
        try:
            blob_name = self._blob_name_from_uri(uri)
            return self._bucket.blob(blob_name).exists()
        except Exception as exc:
            logger.warning(
                "GCS exists check failed — uri=%r error=%s", uri, exc
            )
            return False

    def get_resource_info(self, uri: str) -> Optional[MCPResource]:
        """
        Retrieve metadata for a single GCS blob.

        Reloads the blob to fetch server-side metadata (size, content-type).

        Args:
            uri: GCS URI (``gs://bucket/path``) or bare blob name.

        Returns:
            :class:`MCPResource` with accurate ``size_bytes``, or ``None``
            if the blob does not exist.
        """
        try:
            blob_name = self._blob_name_from_uri(uri)
            blob = self._bucket.blob(blob_name)
            # reload() populates size, content_type, updated, etc.
            blob.reload()
        except Exception:
            return None

        full_uri = f"gs://{self.bucket_name}/{blob_name}"
        return MCPResource(
            uri=full_uri,
            name=blob_name.split("/")[-1],
            mime_type=get_mime_type(blob_name),
            size_bytes=blob.size,
        )


# --- Factory Function ---

def create_mcp_provider(provider_type: str = "local", **kwargs) -> MCPProvider:
    """
    Factory function to create MCP providers.

    Args:
        provider_type: One of ``'local'`` or ``'gcs'``.
        **kwargs: Provider-specific configuration forwarded to the constructor.
            - ``local``: accepts ``base_path: str``
            - ``gcs``: accepts ``bucket_name: str``, ``project: str``,
              ``location: str``

    Returns:
        Configured :class:`MCPProvider` instance.

    Raises:
        ValueError: If ``provider_type`` is not recognised.
    """
    providers = {
        'local': LocalFileMCPProvider,
        'gcs': GCSMCPProvider,
    }

    if provider_type not in providers:
        raise ValueError(
            f"Unknown provider type: {provider_type!r}. "
            f"Available: {list(providers.keys())}"
        )

    return providers[provider_type](**kwargs)
