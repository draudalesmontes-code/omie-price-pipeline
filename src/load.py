import os
from pathlib import Path

from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv

CONTAINER = "landing"

def  upload_folder(container, local_dir: Path, prefix:str) -> None:
    for path in sorted(local_dir.glob("*.csv")):
        blob_name = f"{prefix}/{path.name}"
        with open(path,"rb") as f:
            container.upload_blob(blob_name,f,overwrite=False)
        print(f"uploaded {blob_name}")


def main() -> None:
    load_dotenv()
    conn = os.environ["AZURE_STORAGE_CONNECTION_STRING"]
    service = BlobServiceClient.from_connection_string(conn)
    container = service.get_container_client(CONTAINER)
    upload_folder(container,Path("data/raw"),"raw")
    upload_folder(container, Path("data/clean"), "clean")


if __name__ == "__main__":
    main()

