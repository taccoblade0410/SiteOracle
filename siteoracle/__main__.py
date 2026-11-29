import argparse
from pathlib import Path


def main():
    parser=argparse.ArgumentParser(prog="SiteOracle")
    sub=parser.add_subparsers(dest="action")
    sample=sub.add_parser("sample")
    sample.add_argument("folder",type=Path)
    run=sub.add_parser("screen")
    run.add_argument("pack")
    run.add_argument("project")
    run.add_argument("--config",type=Path)
    sub.add_parser("worker")
    args=parser.parse_args()
    if args.action=="worker":
        from .worker import main as worker
        worker()
    elif args.action=="sample":
        from .pack import sample
        sample(args.folder)
    elif args.action=="screen":
        import json
        from .engine import screen
        print(screen(args.pack,args.project,json.loads(args.config.read_text()) if args.config else None))
    else:
        from .desktop import launch
        launch()


if __name__=="__main__":
    main()
