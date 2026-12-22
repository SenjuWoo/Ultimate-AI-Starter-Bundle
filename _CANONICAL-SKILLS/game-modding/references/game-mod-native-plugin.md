# Native / managed runtime plugins, loaders, hooks

Pin executable build, architecture, loader, SDK/generated headers, ABI/compiler
runtime, managed runtime, addresses/signatures, and dependencies.

Never invent offsets or signatures. Prefer stable IDs, supported APIs, generated
SDKs, and address libraries. Validate init, shutdown, reload, error paths,
thread ownership, and unsupported-build failure.


Ownership, versioning, the evidence ladder and the never-invent laws: `MODDING-LAWS.md` in this folder.
