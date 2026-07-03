"""Tests for kaggle_dataset.py."""

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from click.testing import CliRunner

# Import the module under test
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from kaggle_dataset import (
    KaggleCredentialsError,
    KaggleDatasetExistsError,
    KaggleUploadError,
    create_metadata,
    get_dataset_size,
    sanitize_slug,
    upload_dataset,
    validate_credentials,
)


class TestSanitizeSlug:
    """Tests for sanitize_slug function."""

    def test_lowercase_conversion(self) -> None:
        """Test that text is converted to lowercase."""
        assert sanitize_slug("Test Dataset") == "test-dataset"

    def test_spaces_to_hyphens(self) -> None:
        """Test that spaces are replaced with hyphens."""
        assert sanitize_slug("my dataset") == "my-dataset"

    def test_underscores_to_hyphens(self) -> None:
        """Test that underscores are replaced with hyphens."""
        assert sanitize_slug("my_dataset") == "my-dataset"

    def test_mixed_special_chars(self) -> None:
        """Test handling of mixed special characters."""
        assert sanitize_slug("My Test_Dataset") == "my-test-dataset"

    def test_file_extension_removal(self) -> None:
        """Test that file extensions are removed."""
        assert sanitize_slug("dataset.zip") == "dataset"
        assert sanitize_slug("train.csv") == "train"
        assert sanitize_slug("notebook.ipynb") == "notebook"

    def test_file_with_spaces_and_extension(self) -> None:
        """Test file with spaces and extension."""
        assert sanitize_slug("My Dataset.zip") == "my-dataset"
        assert sanitize_slug("Train Data.csv") == "train-data"


class TestGetDatasetSize:
    """Tests for get_dataset_size function."""

    def test_single_file(self, tmp_path: Path) -> None:
        """Test size calculation for a single file."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("x" * 1000)
        size_gb = get_dataset_size(test_file)
        assert size_gb == 1000 / (1024**3)

    def test_directory(self, tmp_path: Path) -> None:
        """Test size calculation for a directory."""
        (tmp_path / "file1.txt").write_text("x" * 1000)
        (tmp_path / "file2.txt").write_text("x" * 2000)
        size_gb = get_dataset_size(tmp_path)
        assert size_gb == 3000 / (1024**3)

    def test_nested_directory(self, tmp_path: Path) -> None:
        """Test size calculation for nested directories."""
        nested = tmp_path / "subdir"
        nested.mkdir()
        (tmp_path / "file1.txt").write_text("x" * 1000)
        (nested / "file2.txt").write_text("x" * 2000)
        size_gb = get_dataset_size(tmp_path)
        assert size_gb == 3000 / (1024**3)


class TestValidateCredentials:
    """Tests for validate_credentials function."""

    def test_env_vars(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test credentials from environment variables."""
        monkeypatch.setenv("KAGGLE_USERNAME", "testuser")
        monkeypatch.setenv("KAGGLE_KEY", "testtoken")
        username, api_token = validate_credentials()
        assert username == "testuser"
        assert api_token == "testtoken"

    def test_kaggle_json_file_key(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test credentials from kaggle.json file with 'key' field."""
        kaggle_dir = tmp_path / ".kaggle"
        kaggle_dir.mkdir()
        kaggle_json = kaggle_dir / "kaggle.json"
        kaggle_json.write_text(
            json.dumps({"username": "fileuser", "key": "filetoken"})
        )
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        username, api_token = validate_credentials()
        assert username == "fileuser"
        assert api_token == "filetoken"

    def test_kaggle_json_file_token(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test credentials from kaggle.json file with 'token' field."""
        kaggle_dir = tmp_path / ".kaggle"
        kaggle_dir.mkdir()
        kaggle_json = kaggle_dir / "kaggle.json"
        kaggle_json.write_text(
            json.dumps({"username": "fileuser", "token": "filetoken"})
        )
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        username, api_token = validate_credentials()
        assert username == "fileuser"
        assert api_token == "filetoken"

    def test_no_credentials(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test error when no credentials found."""
        monkeypatch.delenv("KAGGLE_USERNAME", raising=False)
        monkeypatch.delenv("KAGGLE_KEY", raising=False)
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        with pytest.raises(KaggleCredentialsError):
            validate_credentials()

    def test_invalid_json(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test error when kaggle.json is invalid."""
        kaggle_dir = tmp_path / ".kaggle"
        kaggle_dir.mkdir()
        kaggle_json = kaggle_dir / "kaggle.json"
        kaggle_json.write_text("invalid json")
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        with pytest.raises(KaggleCredentialsError):
            validate_credentials()


class TestCreateMetadata:
    """Tests for create_metadata function."""

    def test_private_dataset(self, tmp_path: Path) -> None:
        """Test metadata creation for private dataset."""
        create_metadata(tmp_path, "Test Dataset", "test-dataset", "testuser", False)
        metadata_path = tmp_path / "dataset-metadata.json"
        assert metadata_path.exists()

        with open(metadata_path, encoding="utf-8") as f:
            metadata = json.load(f)

        assert metadata["title"] == "Test Dataset"
        assert metadata["id"] == "testuser/test-dataset"
        assert "licenses" in metadata

    def test_public_dataset(self, tmp_path: Path) -> None:
        """Test metadata creation for public dataset."""
        create_metadata(tmp_path, "Test Dataset", "test-dataset", "testuser", True)
        metadata_path = tmp_path / "dataset-metadata.json"
        assert metadata_path.exists()

        with open(metadata_path, encoding="utf-8") as f:
            metadata = json.load(f)

        assert metadata["title"] == "Test Dataset"
        assert metadata["id"] == "testuser/test-dataset"


class TestUploadDataset:
    """Tests for upload_dataset Click command."""

    def setup_method(self) -> None:
        """Set up test fixtures."""
        self.runner = CliRunner()

    def test_path_not_exists(self) -> None:
        """Test error when path does not exist."""
        result = self.runner.invoke(upload_dataset, ["/nonexistent/path"])
        assert result.exit_code != 0

    def test_file_creates_tempdir(self, tmp_path: Path) -> None:
        """Test that single file creates temporary directory."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("test content")

        with patch("kaggle_dataset.validate_credentials", return_value=("testuser", "testkey")):
            with patch("requests.head") as mock_head:
                mock_head.return_value.status_code = 404
                result = self.runner.invoke(
                    upload_dataset,
                    [str(test_file), "--dry-run"],
                )

                assert result.exit_code == 0
                assert "Dry-run mode" in result.output

    def test_directory_uses_directly(self, tmp_path: Path) -> None:
        """Test that directory is used directly."""
        test_dir = tmp_path / "test_dataset"
        test_dir.mkdir()
        (test_dir / "file.txt").write_text("content")

        with patch("kaggle_dataset.validate_credentials", return_value=("testuser", "testkey")):
            with patch("requests.head") as mock_head:
                mock_head.return_value.status_code = 404
                result = self.runner.invoke(
                    upload_dataset,
                    [str(test_dir), "--dry-run"],
                )

                assert result.exit_code == 0

    def test_empty_directory(self, tmp_path: Path) -> None:
        """Test error when directory is empty."""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()

        with patch("kaggle_dataset.validate_credentials", return_value=("testuser", "testkey")):
            with patch("requests.head") as mock_head:
                mock_head.return_value.status_code = 404
                result = self.runner.invoke(
                    upload_dataset,
                    [str(empty_dir), "--dry-run"],
                )

                assert result.exit_code == 1
                assert "empty" in result.output.lower()

    def test_dataset_exists_without_update(self, tmp_path: Path) -> None:
        """Test error when dataset exists without --update flag."""
        test_dir = tmp_path / "test_dataset"
        test_dir.mkdir()
        (test_dir / "file.txt").write_text("content")

        with patch("kaggle_dataset.validate_credentials", return_value=("testuser", "testkey")):
            with patch("requests.head") as mock_head:
                mock_head.return_value.status_code = 200
                result = self.runner.invoke(
                    upload_dataset,
                    [str(test_dir), "--dry-run"],
                )

                assert result.exit_code == 1
                assert "already exists" in result.output

    def test_dataset_exists_with_update(self, tmp_path: Path) -> None:
        """Test that --update flag allows existing dataset."""
        test_dir = tmp_path / "test_dataset"
        test_dir.mkdir()
        (test_dir / "file.txt").write_text("content")

        with patch("kaggle_dataset.validate_credentials", return_value=("testuser", "testkey")):
            with patch("requests.head") as mock_head:
                mock_head.return_value.status_code = 200
                result = self.runner.invoke(
                    upload_dataset,
                    [str(test_dir), "--update", "--dry-run"],
                )

                assert result.exit_code == 0
                assert "Dry-run mode" in result.output

    def test_dry_run(self, tmp_path: Path) -> None:
        """Test that --dry-run simulates without uploading."""
        test_dir = tmp_path / "test_dataset"
        test_dir.mkdir()
        (test_dir / "file.txt").write_text("content")

        with patch("kaggle_dataset.validate_credentials", return_value=("testuser", "testkey")):
            with patch("requests.head") as mock_head:
                mock_head.return_value.status_code = 404
                result = self.runner.invoke(
                    upload_dataset,
                    [str(test_dir), "--dry-run"],
                )

                assert result.exit_code == 0
                assert "Dry-run mode" in result.output

    def test_custom_title_slug(self, tmp_path: Path) -> None:
        """Test custom title and slug options."""
        test_dir = tmp_path / "test_dataset"
        test_dir.mkdir()
        (test_dir / "file.txt").write_text("content")

        with patch("kaggle_dataset.validate_credentials", return_value=("testuser", "testkey")):
            with patch("requests.head") as mock_head:
                mock_head.return_value.status_code = 404
                result = self.runner.invoke(
                    upload_dataset,
                    [
                        str(test_dir),
                        "--title",
                        "Custom Title",
                        "--slug",
                        "custom-slug",
                        "--dry-run",
                    ],
                )

                assert result.exit_code == 0
                assert "testuser/custom-slug" in result.output

    def test_public_flag(self, tmp_path: Path) -> None:
        """Test --public flag."""
        test_dir = tmp_path / "test_dataset"
        test_dir.mkdir()
        (test_dir / "file.txt").write_text("content")

        with patch("kaggle_dataset.validate_credentials", return_value=("testuser", "testkey")):
            with patch("requests.head") as mock_head:
                mock_head.return_value.status_code = 404
                result = self.runner.invoke(
                    upload_dataset,
                    [str(test_dir), "--public", "--dry-run"],
                )

                assert result.exit_code == 0
                assert "Public: True" in result.output

    def test_private_flag(self, tmp_path: Path) -> None:
        """Test --private flag (default)."""
        test_dir = tmp_path / "test_dataset"
        test_dir.mkdir()
        (test_dir / "file.txt").write_text("content")

        with patch("kaggle_dataset.validate_credentials", return_value=("testuser", "testkey")):
            with patch("requests.head") as mock_head:
                mock_head.return_value.status_code = 404
                result = self.runner.invoke(
                    upload_dataset,
                    [str(test_dir), "--private", "--dry-run"],
                )

                assert result.exit_code == 0
                assert "Public: False" in result.output
