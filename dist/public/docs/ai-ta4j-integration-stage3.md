# AI × ta4j Integration — Stage 3 Catalog Synchronisation

_Date: 2025-10-24_

## 1. Objectives
- Generate a machine-readable catalog of ta4j indicators directly from the Java source tree.
- Merge the generated metadata with orchestrator overrides to maintain curated names, descriptions, and parameter hints.
- Expose the unified registry to Python services and the frontend so indicator definitions stay in sync with upstream ta4j updates.

## 2. Implementation Summary
- **Catalog generation**: `CatalogGeneratorMain` in `ta4j-core` now emits `ta4j-catalog.json` (173 descriptors) using Jackson + Reflections. IDs are normalised to snake_case and strip the `Indicator` suffix for orchestrator compatibility.
- **Synchronization tool**: Added `orchestrator/indicator_catalog_sync.py` which merges the generated JSON with `indicator_registry.yaml`, skipping abstract classes and preserving manual overrides (names, descriptions, parameters). The tool writes `indicator_registry.generated.yaml` and tags auto-discovered entries with `ta4j`.
- **Registry loader**: `load_registry` now accepts the generated overlay; constructor metadata, package names, and ta4j class names are cached alongside manual attributes for downstream consumers.
- **Safety net**: New pytest `orchestrator/tests/test_indicator_registry_sync.py` validates that overlay data augments rather than overwrites manual definitions (particularly parameter defaults and descriptive text).

## 3. Usage Flow
1. Build the Java catalog
   ```powershell
   cd ta4j-core
   ..\tools\apache-maven-3.9.9\apache-maven-3.9.9\bin\mvn.cmd --% org.codehaus.mojo:exec-maven-plugin:3.1.0:java -Dexec.mainClass=org.ta4j.core.catalog.CatalogGeneratorMain -Dexec.args=target\ta4j-catalog.json
   ```
2. Sync into the orchestrator registry
   ```powershell
   cd ..
   python orchestrator\indicator_catalog_sync.py ta4j-core\target\ta4j-catalog.json --output orchestrator\indicator_registry.generated.yaml
   ```
3. Restart orchestrator services (or call `clear_registry_cache()` in-process) to pick up the refreshed catalog.

## 4. Next Steps
- Stage 4 will surface this registrar via API endpoints (`/indicators`, `/strategies`) and wire the frontend indicator explorer to the merged registry.
- Consider storing generated files as build artefacts in CI to avoid committing 4k-line YAML snapshots in feature branches.
- Evaluate additional metadata (e.g., warm-up period, parameter ranges) that could be mined from ta4j constructors and injected into manual overrides automatically.
