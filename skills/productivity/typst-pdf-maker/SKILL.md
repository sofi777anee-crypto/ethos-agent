---
name: typst-pdf-maker
description: Create precise, structured PDF documents with Typst.
version: 0.1.0
author: User, Ethos Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  ethos:
    tags: [PDF, Typst, reports, typography]
    related_skills: [office-documents]
---
# Typst PDF maker

## When to Use
Use it for structured reports, academic documents, resumes, code-rich documents, mathematical typesetting, or precise PDF layouts when Markdown conversion is insufficient.

## Workflow
1. Check whether the `typst` executable is installed before attempting a build. If it is missing, report the prerequisite rather than claiming success.
2. Inspect the source and acceptance criteria once, then record a compact content manifest before choosing a template or package.
3. Prefer a small, reproducible document structure and only use packages or assets that are available and documented.
4. Keep source files and generated PDFs separate; do not overwrite user originals.
5. Compile, inspect compiler warnings, and verify the resulting PDF page count, text, fonts, images, and layout.
6. For Arabic or other non-Latin text, verify font coverage and directionality explicitly.
7. Return the source path, PDF path, build command, and verification result.

## Safety
Do not fetch arbitrary packages or execute embedded shell commands without explicit authorization. A successful compiler exit alone is not visual verification.
