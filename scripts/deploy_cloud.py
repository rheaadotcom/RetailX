"""Build by default. Explicit apply is required to upload code or deploy a stack."""
import argparse
import hashlib
import os
import re
import subprocess
from pathlib import Path

from scripts.build_lambda import build, ARTIFACT

TEMPLATE = Path(__file__).resolve().parents[1]/"infra"/"dashboard.yaml"


def deploy(origin, release=None, apply=False):
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(:[0-9]+)?", origin):
        raise ValueError("Use one HTTPS origin without a path")
    digest = build() if release is None else release
    if not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("Use a previously deployed SHA256")
    print("Release", digest)
    if not apply:
        print("Dry run. No uploads or infrastructure changes.")
        return
    import boto3
    import json
    from cloud.contract import LATEST, object_key, validate, validate_manifest
    from pipeline.publish_dashboard import read_object
    bucket = os.environ["RETAILX_S3_BUCKET"]
    region = os.getenv("AWS_REGION","ap-south-1")
    session = boto3.Session(region_name=region)
    s3 = session.client("s3")
    account = session.client("sts").get_caller_identity()["Account"]
    guard = dict(ExpectedBucketOwner=account, Bucket=bucket)
    if (s3.get_bucket_location(**guard)["LocationConstraint"] or "us-east-1") != region:
        raise ValueError("Bucket region mismatch")
    controls = s3.get_public_access_block(**guard)["PublicAccessBlockConfiguration"]
    if len(controls)!=4 or not all(controls.values()):
        raise ValueError("Private storage required")
    manifest = json.loads(read_object(s3,bucket,LATEST)[0])
    validate_manifest(manifest)
    dataset = read_object(s3,bucket,object_key(manifest["version"]))[0]
    if hashlib.sha256(dataset).hexdigest() != manifest["sha256"]:
        raise ValueError("Snapshot integrity check failed")
    validate(json.loads(dataset))
    key = f"artifacts/retailx/{digest}.zip"
    try:
        code = read_object(s3,bucket,key)[0]
    except s3.exceptions.NoSuchKey:
        if release is not None:
            raise
        s3.put_object(**guard, Key=key, Body=ARTIFACT.read_bytes(), IfNoneMatch="*", ServerSideEncryption="AES256")
        code = read_object(s3,bucket,key)[0]
    if hashlib.sha256(code).hexdigest() != digest:
        raise ValueError("Unexpected deployment archive")
    subprocess.run(["aws","cloudformation","deploy","--region",region,"--stack-name","retailx-dashboard",
                    "--template-file",str(TEMPLATE),"--capabilities","CAPABILITY_IAM","--no-fail-on-empty-changeset",
                    "--parameter-overrides","Bucket="+bucket,"ArtifactHash="+digest,"WebOrigin="+origin],check=True)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--origin",required=True)
    parser.add_argument("--apply-public-aggregates",action="store_true")
    args=parser.parse_args()
    deploy(args.origin,apply=args.apply_public_aggregates)
