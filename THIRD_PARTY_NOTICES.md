# Third-party notices

This repository is licensed as stated in `README.md` (code: Apache-2.0, `LICENSE`; benchmark data and documentation:
CC BY 4.0, `LICENSE-DATA`). The following third-party material keeps its own licence and is **not** covered by those
grants.

## Animate UI (adapted component)

- **File:** `frontend/src/components/anim/collapsible.tsx`
- **Source:** Animate UI, `collapsible.tsx` (https://github.com/imskyleen/animate-ui), verified 2026-10-06
- **Licence:** MIT + Commons Clause, as published by that project. The Commons Clause restricts selling the software,
  or a product whose value derives substantially from it; read the project's licence before reusing this file.
- **Changes:** imports `@radix-ui/react-collapsible` directly instead of the `radix-ui` meta-package; the className
  API is unchanged.

`frontend/src/components/anim/primitives.tsx` is this project's own code (it follows the same Radix + motion pattern,
but copies nothing from Animate UI) and is Apache-2.0.

## Package dependencies

Python and npm dependencies are installed from their registries and are not vendored here; each keeps its own
licence (see `pyproject.toml` and `frontend/package-lock.json`).
