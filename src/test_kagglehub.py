import kagglehub


from kagglehub import config
print(config._get_kaggle_credentials_file())
import json
creds_file = config._get_kaggle_credentials_file()
print("File:", creds_file)
with open(creds_file) as f:
    print("Contenuto:", json.load(f))

# Non impostare variabili d'ambiente - lascia che legga da ~/.kaggle/kaggle.json
path = kagglehub.dataset_upload(
    handle="enricomautone77/catvsdogs",
    local_dataset_dir="/tmp/test_upload",
)
print("Uploaded to:", path)