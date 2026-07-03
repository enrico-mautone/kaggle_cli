#!/usr/bin/env python3
"""CLI script for uploading Kaggle dataset upload CLI script."""

import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Optional

import click
import requests
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

console = Console()


class KaggleCredentialsError(Exception):
    """Raised when Kaggle credentials are not found or invalid."""

    pass


class KaggleDatasetExistsError(Exception):
    """Raised when dataset already exists without --update flag."""

    pass


class KaggleUploadError(Exception):
    """Raised when dataset upload fails."""

    pass


def validate_credentials() -> tuple[str, str]:
    """Validate Kaggle credentials from environment or config file.

    Returns:
        Tuple of (username, api_token).

    Raises:
        KaggleCredentialsError: If credentials are not found.
    """
    username = os.environ.get("KAGGLE_USERNAME")
    api_token = os.environ.get("KAGGLE_KEY")

    if username and api_token:
        return username, api_token

    kaggle_json_path = Path.home() / ".kaggle" / "kaggle.json"
    if kaggle_json_path.exists():
        try:
            with open(kaggle_json_path, encoding="utf-8") as f:
                config = json.load(f)
                username = config["username"]
                # Supporta sia il vecchio formato (key) che il nuovo (token)
                api_token = config.get("key") or config.get("token")
                if not api_token:
                    raise KaggleCredentialsError(
                        "kaggle.json non contiene 'key' né 'token'."
                    )
                return username, api_token
        except (KeyError, json.JSONDecodeError) as e:
            raise KaggleCredentialsError(f"Invalid Kaggle config file: {e}") from e

    raise KaggleCredentialsError(
        "Kaggle credentials not found. "
        "Set KAGGLE_USERNAME and KAGGLE_KEY environment variables, "
        "or create ~/.kaggle/kaggle.json with your API token. "
        "Get your API token from: https://www.kaggle.com/settings"
    )


def sanitize_slug(text: str) -> str:
    """Sanitize text to create a valid Kaggle dataset slug.

    Args:
        text: Input text to sanitize.

    Returns:
        Lowercase slug with spaces replaced by hyphens and file extension removed.
    """
    # Remove file extension if present
    slug = Path(text).stem
    # Convert to lowercase and replace spaces/underscores with hyphens
    return slug.lower().replace(" ", "-").replace("_", "-")


def get_dataset_size(path: Path) -> float:
    """Calculate total size of a file or directory in GB.

    Args:
        path: Path to file or directory.

    Returns:
        Size in gigabytes (GB).
    """
    if path.is_file():
        return path.stat().st_size / (1024**3)

    total_size = 0
    for item in path.rglob("*"):
        if item.is_file():
            total_size += item.stat().st_size

    return total_size / (1024**3)


def create_metadata(
    path: Path,
    title: str,
    slug: str,
    username: str,
    is_public: bool,
) -> None:
    """Create dataset-metadata.json file in the dataset directory.

    Args:
        path: Path to dataset directory.
        title: Dataset title.
        slug: Dataset slug.
        username: Kaggle username.
        is_public: Whether dataset should be public.
    """
    metadata = {
        "title": title,
        "id": f"{username}/{slug}",
        "licenses": [{"name": "CC0-1.0"}],
    }

    if is_public:
        metadata["licenses"][0]["name"] = "CC0-1.0"

    metadata_path = path / "dataset-metadata.json"
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)


def upload_file_blob(file_path: Path, api_token: str) -> str:
    """Carica un file sul blob storage di Kaggle e restituisce il token."""
    headers = {"Authorization": f"Bearer {api_token}"}
    
    start_url = "https://www.kaggle.com/api/v1/blobs/upload"
    payload = {
        "name": file_path.name,
        "totalSize": file_path.stat().st_size,
        "lastModifiedEpochSeconds": int(file_path.stat().st_mtime),  # <-- aggiunto
    }
    response = requests.post(
        start_url,
        headers={**headers, "Content-Type": "application/json"},
        json=payload,
    )
    
    print(f"STATUS: {response.status_code}")
    print(f"RESPONSE: {response.text}")
    
    response.raise_for_status()
    blob_info = response.json()
    
    with open(file_path, "rb") as f:
        requests.put(blob_info["createUrl"], data=f)
    
    return blob_info["token"]
    
def upload_dataset_direct(
    work_path: Path,
    dataset_id: str,
    api_token: str,
    is_public: bool,
    update: bool,
    message: str,
) -> None:
    """Upload dataset usando requests con Bearer token."""
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json",
    }

    username, slug = dataset_id.split("/")

    # Ottieni token per tutti i file
    file_tokens = []
    for f in work_path.iterdir():
        if f.name != "dataset-metadata.json":
            console.print(f"[INFO] Uploading {f.name}...")
            token = upload_file_blob(f, api_token)
            file_tokens.append({"token": token})

    if update:
        # Crea nuova versione
        url = f"https://www.kaggle.com/api/v1/datasets/{username}/{slug}/versions"
        payload = {
            "versionNotes": message,
            "files": file_tokens,
        }
    else:
        # Crea nuovo dataset
        url = "https://www.kaggle.com/api/v1/datasets"
        payload = {
            "ownerSlug": username,
            "slug": slug,
            "title": slug,
            "isPrivate": not is_public,
            "licenseName": "CC0-1.0",
            "files": file_tokens,
        }

    response = requests.post(url, headers=headers, json=payload)
    response.raise_for_status()
    console.print("[OK] Dataset uploaded successfully!")


@click.command()
@click.argument("path", type=click.Path(exists=True))
@click.option(
    "--title",
    help="Title of the dataset on Kaggle (default: filename/dirname)",
)
@click.option(
    "--slug",
    help="URL identifier for the dataset (default: derived from title)",
)
@click.option(
    "--public",
    "is_public",
    flag_value=True,
    default=False,
    help="Make dataset public (default: private)",
)
@click.option(
    "--private",
    "is_public",
    flag_value=False,
    default=False,
    help="Make dataset private (default)",
)
@click.option(
    "--update",
    "update",
    is_flag=True,
    help="Create new version if dataset exists",
)
@click.option(
    "--message",
    default="New version",
    help="Version message (used with --update)",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Simulate the operation without uploading",
)
def upload_dataset(
    path: str,
    title: Optional[str],
    slug: Optional[str],
    is_public: bool,
    update: bool,
    message: str,
    dry_run: bool,
) -> None:
    """Upload a file or directory as a Kaggle dataset.

    PATH: Path to file or directory to upload.
    """
    input_path = Path(path).resolve()

    try:
        # Validate credentials
        console.print("[INFO] Validating Kaggle credentials...")
        username, api_token = validate_credentials()
        console.print("[OK]   Credentials found.")

        # Determine title and slug
        if title is None:
            title = input_path.name

        if slug is None:
            slug = sanitize_slug(title)

        dataset_id = f"{username}/{slug}"

        console.print(f"[INFO] Dataset ID: {dataset_id}")

        # Handle file vs directory
        temp_dir: Optional[Path] = None
        if input_path.is_file():
            console.print("[INFO] Single file detected, creating temp directory...")
            temp_dir = Path(tempfile.mkdtemp())
            shutil.copy2(input_path, temp_dir / input_path.name)
            work_path = temp_dir
        else:
            work_path = input_path

        # Validate directory not empty
        if not any(work_path.iterdir()):
            raise KaggleUploadError(
                f"Directory is empty: {work_path}"
            )

        # Check dataset size
        size_gb = get_dataset_size(work_path)
        if size_gb > 100:
            console.print(
                f"[WARNING] Dataset size ({size_gb:.2f} GB) "
                "exceeds 100 GB Kaggle limit."
            )

        # Create metadata
        console.print("[INFO] Creating dataset metadata...")
        create_metadata(work_path, title, slug, username, is_public)

        # Check if dataset exists (using a simple HEAD request)
        console.print("[INFO] Checking if dataset exists...")
        try:
            headers = {"Authorization": f"Bearer {api_token}"}
            response = requests.head(
                f"https://www.kaggle.com/api/v1/datasets/{dataset_id}",
                headers=headers,
            )
            dataset_exists = response.status_code == 200
        except Exception:
            dataset_exists = False

        if dataset_exists and not update:
            raise KaggleDatasetExistsError(
                f'Dataset "{dataset_id}" already exists. '
                "Use --update to create a new version."
            )

        if dry_run:
            console.print("[INFO] Dry-run mode - no upload performed.")
            console.print(f"[INFO] Would upload: {work_path}")
            console.print(f"[INFO] Dataset ID: {dataset_id}")
            console.print(f"[INFO] Public: {is_public}")
            if dataset_exists and update:
                console.print(f"[INFO] Would create new version: {message}")
            return

        # Upload dataset using direct requests
        console.print("[INFO] Uploading dataset...")
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            task = progress.add_task("Uploading...", total=None)

            try:
                upload_dataset_direct(
                    work_path,
                    dataset_id,
                    api_token,
                    is_public,
                    dataset_exists and update,
                    message,
                )
            except Exception as e:
                raise KaggleUploadError(f"Upload failed: {e}") from e

            progress.update(task, completed=True)

        # Clean up temp directory
        if temp_dir:
            shutil.rmtree(temp_dir)

        # Print success URL
        url = f"https://www.kaggle.com/datasets/{dataset_id}"
        console.print(f"[OK]   Dataset uploaded: {url}")

    except KaggleCredentialsError as e:
        console.print(f"[ERRORE] {e}")
        raise SystemExit(1)
    except KaggleDatasetExistsError as e:
        console.print(f"[ERRORE] {e}")
        raise SystemExit(1)
    except KaggleUploadError as e:
        console.print(f"[ERRORE] {e}")
        raise SystemExit(1)
    except Exception as e:
        console.print(f"[ERRORE] Unexpected error: {e}")
        raise SystemExit(1)


if __name__ == "__main__":
    upload_dataset()
