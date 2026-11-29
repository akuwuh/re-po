"""
Map file paths to GitHub (linguist) language names.

Used by contributions mode, where language totals come from the lines a user
added in their own commits rather than GitHub's per-repo byte counts. Only
programming/markup languages are mapped; data and prose files (JSON, YAML,
Markdown, ...) return ``None`` and are ignored, mirroring GitHub's language bar.
"""

from __future__ import annotations

import posixpath
from typing import Optional

EXTENSION_LANGUAGES = {
    # Python family
    ".py": "Python", ".pyi": "Python", ".pyw": "Python",
    ".pyx": "Cython", ".pxd": "Cython",
    ".ipynb": "Jupyter Notebook",
    # Web
    ".ts": "TypeScript", ".tsx": "TypeScript", ".mts": "TypeScript", ".cts": "TypeScript",
    ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".html": "HTML", ".htm": "HTML",
    ".css": "CSS", ".scss": "SCSS", ".sass": "Sass", ".less": "Less",
    ".svelte": "Svelte", ".vue": "Vue", ".astro": "Astro",
    # Systems
    ".c": "C", ".h": "C",
    ".cpp": "C++", ".cc": "C++", ".cxx": "C++", ".hpp": "C++", ".hh": "C++", ".hxx": "C++", ".ino": "C++",
    ".cu": "Cuda", ".cuh": "Cuda",
    ".rs": "Rust", ".go": "Go", ".zig": "Zig",
    ".s": "Assembly", ".asm": "Assembly",
    ".v": "Verilog", ".sv": "SystemVerilog", ".svh": "SystemVerilog",
    ".vhd": "VHDL", ".vhdl": "VHDL", ".tcl": "Tcl",
    # JVM / .NET / mobile
    ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin", ".scala": "Scala", ".groovy": "Groovy",
    ".cs": "C#", ".fs": "F#", ".swift": "Swift", ".m": "Objective-C", ".mm": "Objective-C++",
    ".dart": "Dart",
    # Scripting / functional / misc
    ".rb": "Ruby", ".php": "PHP", ".pl": "Perl", ".lua": "Lua", ".r": "R", ".jl": "Julia",
    ".sh": "Shell", ".bash": "Shell", ".zsh": "Shell", ".ps1": "PowerShell",
    ".hs": "Haskell", ".ml": "OCaml", ".ex": "Elixir", ".exs": "Elixir", ".erl": "Erlang",
    ".clj": "Clojure", ".elm": "Elm", ".nix": "Nix",
    ".sql": "SQL", ".tf": "HCL", ".hcl": "HCL",
    ".glsl": "GLSL", ".wgsl": "WGSL", ".sol": "Solidity", ".mojo": "Mojo",
    ".cmake": "CMake", ".mk": "Makefile",
}

FILENAME_LANGUAGES = {
    "dockerfile": "Dockerfile",
    "makefile": "Makefile",
    "gnumakefile": "Makefile",
    "cmakelists.txt": "CMake",
    "justfile": "Just",
}

# Path segments that almost always hold vendored or generated code.
EXCLUDED_DIRS = frozenset({
    "node_modules", "vendor", "third_party", "third-party", "thirdparty",
    "dist", "build", "out", ".next", ".venv", "venv", "site-packages",
    "__pycache__", "target", "generated", ".git",
})

EXCLUDED_FILENAMES = frozenset({
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb",
    "cargo.lock", "poetry.lock", "uv.lock", "pipfile.lock", "go.sum",
})


def language_for_path(path: str) -> Optional[str]:
    """Return the language for ``path`` or ``None`` if it shouldn't count."""
    if not path:
        return None
    normalized = path.replace("\\", "/")
    parts = [p.lower() for p in normalized.split("/")]
    if any(part in EXCLUDED_DIRS for part in parts[:-1]):
        return None

    filename = parts[-1]
    if filename in EXCLUDED_FILENAMES:
        return None
    if filename.endswith((".min.js", ".min.css", ".d.ts", ".pb.go", "_pb2.py")):
        return None
    if filename in FILENAME_LANGUAGES:
        return FILENAME_LANGUAGES[filename]
    if filename.startswith("dockerfile."):
        return "Dockerfile"

    _, ext = posixpath.splitext(filename)
    return EXTENSION_LANGUAGES.get(ext)
