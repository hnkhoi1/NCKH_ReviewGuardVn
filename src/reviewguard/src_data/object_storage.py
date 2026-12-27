"""Private S3-compatible image persistence; local files are only a cache."""
import os
from functools import lru_cache
from pathlib import Path


def enabled():return bool(os.getenv('STORAGE_BUCKET'))

@lru_cache(maxsize=1)
def client():
    import boto3
    from botocore.config import Config
    return boto3.client('s3',endpoint_url=os.environ['STORAGE_ENDPOINT_URL'],
        aws_access_key_id=os.environ['STORAGE_ACCESS_KEY_ID'],
        aws_secret_access_key=os.environ['STORAGE_SECRET_ACCESS_KEY'],
        region_name=os.getenv('STORAGE_REGION','us-east-1'),
        config=Config(signature_version='s3v4',s3={'addressing_style':'path'}))

def key(root,path):return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()

def exists(root,path):
    if not enabled():return path.exists()
    try:
        client().head_object(Bucket=os.environ['STORAGE_BUCKET'],Key=key(root,path))
        return True
    except Exception as exc:
        if getattr(exc,'response',{}).get('Error',{}).get('Code') in ('404','NoSuchKey','NotFound'):return False
        raise

def persist(root,path):
    if enabled():
        client().put_object(Bucket=os.environ['STORAGE_BUCKET'],Key=key(root,path),Body=path.read_bytes(),
                            ContentType={'jpg':'image/jpeg','png':'image/png','webp':'image/webp','gif':'image/gif'}[path.suffix[1:]])

def ensure_local(root,path):
    if enabled() and not path.exists():
        try:body=client().get_object(Bucket=os.environ['STORAGE_BUCKET'],Key=key(root,path))['Body']
        except Exception as exc:
            if getattr(exc,'response',{}).get('Error',{}).get('Code') in ('404','NoSuchKey','NotFound'):return
            raise
        import tempfile
        path.parent.mkdir(parents=True,exist_ok=True)
        fd,name=tempfile.mkstemp(dir=path.parent)
        try:
            with os.fdopen(fd,'wb') as handle:handle.write(body.read())
            os.replace(name,path)
        finally:
            body.close()
            if os.path.exists(name):os.unlink(name)

def remove(root,path):
    if enabled():client().delete_object(Bucket=os.environ['STORAGE_BUCKET'],Key=key(root,path))
    path.unlink(missing_ok=True)
