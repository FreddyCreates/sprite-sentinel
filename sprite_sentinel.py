"""Standalone Sprite Sentinel owner service. Local/private by default."""
import argparse
from pocket_voice import service, REPO

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", required=True, help="exact owner-approved public GitHub owner/repo")
    p.add_argument("--db",required=True)
    p.add_argument("--token-file",required=True)
    p.add_argument("--port",type=int,default=8080)
    a=p.parse_args()
    if not REPO.fullmatch(a.repo):
        p.error("exact repository required")
    # No arbitrary URL, public listener or repository modification.
    a.repo=[a.repo]
    a.host="127.0.0.1"
    a.gateway="http://sprite.internal/v1/gateway"
    a.fixture=False
    service(a)

if __name__=="__main__":
    main()
