#!/usr/bin/env python3
"""Report the container runtime contract gate; exit 0 only when allowed."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__),".."))
from src.container_runtime import ContainerRuntimePlatform
from src.container_runtime.reports import render_summary
def main():
    p=ContainerRuntimePlatform()
    print(render_summary(p.summary(),p.gate()),end="")
    return 0 if p.gate()["gate"]=="allowed" else 2
if __name__=="__main__": raise SystemExit(main())
