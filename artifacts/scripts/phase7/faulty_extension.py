#!/usr/bin/env python3
"""Phase 7: a faulty extension/plugin process that dies on start (isolation probe)."""
import argparse
import sys
import time

ap = argparse.ArgumentParser()
ap.add_argument("--fail", default="1")
a = ap.parse_args()
time.sleep(0.2)
print("extension starting; simulated defect -> exit", flush=True)
sys.exit(7)
