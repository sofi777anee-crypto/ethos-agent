---
name: read-special-images
description: Read dense or high-resolution images with calibrated OCR.
version: 0.1.0
author: User, Ethos Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  ethos:
    tags: [OCR, screenshots, panoramas, documents]
    related_skills: [image-processing, pdf]
---
# Reading special images

## When to Use
A wide or high-resolution image is not automatically unreadable. First assess whether the requested text or relationship is legible in the original view. Preprocess only when the requested details cannot be read reliably.

## Workflow
1. Preserve the original and inspect its real dimensions and orientation.
2. If the requested region is readable, read it directly without unnecessary tiling.
3. If only a region is unclear, make a focused crop at native resolution.
4. If the whole image is a dense panorama or long screenshot, create ordered overlapping tiles and retain their reading order.
5. For OCR, report uncertain characters, missing areas, language assumptions, and reading order. Never fill gaps by guessing.
6. Compare extracted text against visible labels, numbers, and page boundaries.

## Boundaries
This skill reads or deterministically rearranges existing pixels. It does not create new visual content or repair information absent from the source.
