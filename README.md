# kaggle_cli

A CLI to automate Kaggle operations.

## Installation

```bash
pip install -r requirements.txt
```

Or for development with testing dependencies:

```bash
pip install -e ".[dev]"
```

## Kaggle Dataset Upload

Upload files or directories to Kaggle as datasets.

### Configuration

Before using the upload script, configure your Kaggle credentials:

**Option 1: Environment Variables**
```bash
export KAGGLE_USERNAME="your_username"
export KAGGLE_KEY="your_api_token"
```

**Option 2: Kaggle Config File**
```bash
mkdir -p ~/.kaggle
# Create ~/.kaggle/kaggle.json with:
# {"username":"your_username","key":"your_api_token"}
chmod 600 ~/.kaggle/kaggle.json
```

Get your API token from: https://www.kaggle.com/settings

### Usage

```bash
python src/kaggle_dataset.py <path> [options]
```

**Arguments:**
- `path` - Path to file or directory to upload

**Options:**
- `--title TEXT` - Dataset title (default: filename/dirname)
- `--slug TEXT` - URL identifier (default: derived from title)
- `--public` - Make dataset public (default: private)
- `--private` - Make dataset private (default)
- `--update` - Create new version if dataset exists
- `--message TEXT` - Version message (used with --update)
- `--dry-run` - Simulate without uploading

### Examples

Upload a single file:
```bash
python src/kaggle_dataset.py data/train.csv --title "Training Data"
```

Upload a directory:
```bash
python src/kaggle_dataset.py data/my-dataset --public
```

Update an existing dataset:
```bash
python src/kaggle_dataset.py data/my-dataset --update --message "Added new features"
```

Dry-run to test:
```bash
python src/kaggle_dataset.py data/my-dataset --dry-run
```

## Testing

Run tests with pytest:

```bash
pytest tests/ -v
```

## Development

Linting:
```bash
ruff check src/ tests/
ruff format src/ tests/
```

Type checking:
```bash
mypy src/
```
