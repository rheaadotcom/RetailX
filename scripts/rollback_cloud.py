"""Redeploy a previously verified artifact. S3 data remains unchanged."""
import argparse
from scripts.deploy_cloud import deploy

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--origin",required=True)
    parser.add_argument("--release",required=True)
    parser.add_argument("--apply-public-aggregates",action="store_true")
    args=parser.parse_args()
    deploy(args.origin,release=args.release,apply=args.apply_public_aggregates)
