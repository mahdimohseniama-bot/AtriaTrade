#!/usr/bin/env python3
"""
[ATRIA-CORE-INSPECTOR] FULL REPOSITORY ARCHITECTURE & STRATEGY CATALOG
Visualizes components, modules, strategies, and quantitative engines.
"""

import os
import sys

def scan_project(base_dir="."):
    print("=" * 80)
    print("               >>> ATRIA-TRADE SYSTEM ARCHITECTURE OVERVIEW <<<               ")
    print("=" * 80)
    
    total_files = 0
    total_lines = 0
    categories = {}
    
    for root, dirs, files in os.walk(base_dir):
        # Exclude git, cache, and virtual environment directories
        if any(ignored in root for ignored in [".git", "__pycache__", "venv", ".pytest_cache", ".idea"]):
            continue
            
        py_files = [f for f in files if f.endswith(".py")]
        if not py_files:
            continue
            
        rel_path = os.path.relpath(root, base_dir)
        categories[rel_path] = []
        
        for f in py_files:
            total_files += 1
            f_path = os.path.join(root, f)
            try:
                with open(f_path, "r", encoding="utf-8", errors="ignore") as fp:
                    lines = sum(1 for _ in fp)
            except Exception:
                lines = 0
            total_lines += lines
            categories[rel_path].append((f, lines))

    print(f"\n[+] Total Python Engines / Modules: {total_files}")
    print(f"[+] Total Code Base Volume        : {total_lines:,} Lines of Code\n")
    print("-" * 80)
    print(f"{'DIRECTORY / SUBSYSTEM':<45} | {'FILES':<8} | {'LINES OF CODE'}")
    print("-" * 80)

    for folder, file_list in sorted(categories.items()):
        sub_lines = sum(l for _, l in file_list)
        print(f"{folder:<45} | {len(file_list):<8} | {sub_lines:,}")
        
    print("=" * 80)
    print("                       DETAILED ENGINE & STRATEGY CATALOG                     ")
    print("=" * 80)

    for folder, file_list in sorted(categories.items()):
        if any(k in folder for k in ["core", "strategies", "analysis", "adapters", "backtest"]):
            print(f"\n[SUB-SYSTEM]: {folder}")
            for fname, lcount in sorted(file_list):
                print(f"  ├── {fname:<40} ({lcount} lines)")

    print("\n" + "=" * 80)
    print("                   [CATALOG GENERATION COMPLETE]                              ")
    print("=" * 80)

if __name__ == "__main__":
    scan_project(".")
