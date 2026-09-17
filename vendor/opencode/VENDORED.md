# Vendored OpenCode

This directory contains the OpenCode source vendored from the official repository:

- Repository: https://github.com/anomalyco/opencode
- Revision: `5a8335857b0ebec44ef6aa1d52b339cf25c329ca`
- License: MIT (see `LICENSE`)
- Upstream documentation: https://opencode.ai/docs/

The repository's internal `.git` directory and generated dependency/build folders are intentionally excluded. The vendored source is not automatically used by Hermes; `scripts/install-opencode.sh` remains the supported runtime installer unless a future integration explicitly builds or launches this source.
