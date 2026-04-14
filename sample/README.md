# Sample meshes

This directory is for test mesh inputs. Actual files are git-ignored (too large for source control).

Known test files living at repo root (two levels up):

- `../../../../GTC26_SPARK_LookDev.usd` — 63.6 MB, 435 mesh prims. Used in the original POC demo and referenced by Task 1 (USD material binding research).
- `../../../../robot-arm_夾爪關節.glb` — 65.1 MB. Referenced by Task 24 (manual validation smoke run).

To run tasks that reference `sample/`, either:

1. Symlink into this directory:
   ```
   ln -s ../../../../GTC26_SPARK_LookDev.usd sample/
   ln -s ../../../../robot-arm_夾爪關節.glb sample/
   ```
2. Or pass absolute paths when invoking scripts.
