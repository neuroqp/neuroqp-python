# Changelog

All notable changes to NeuroQP Python are recorded here.

## 0.2.0 — 2026-12-31

### Upgrading from 0.1.0

The SDK still reads NeuroQP export format v2. Existing analyses that assume
every slice has an animal or an anterior-posterior coordinate should check
for `None` before using those values. A coordinate of zero is valid.
Use `export.slices` to include unassigned slices.

- `slice_.animal`, `slice_.animal_id`, `slice_.slice_coordinate_mm` and the
  `slice_.ap_mm` alias expose missing assignments or positions as `None`.
  A registration can also lack a coordinate.
- Training runs can omit final metrics, raw metrics or both. Missing values
  are `None`. Recorded zeros and empty histories are preserved.
- Stricter validation can flag inconsistent exports that previously appeared
  complete. Run `neuroqp validate` before reusing an export in an analysis.

### Reading and validating exports

- Check `export.project.pixel_size_source` or `neuroqp inspect` to distinguish
  nominal pixel sizes awaiting atlas fitting from calibrated measurements.
- Open exports with independently recorded timestamps, configured atlases
  without registration data, and image names shortened or extended by the exporter.
  Preserve additional registration fields and Unicode in training samples.
- Validate classification masks against the original cutoff before float32
  rounding. Use the exported `is_positive` array to reproduce the classification.
- Report invalid pixel sizes, repeated modules, missing classification fields,
  inconsistent training summaries, duplicate cell IDs, out-of-range scores and
  result files assigned to the wrong slice. Unreadable result files now raise
  `InvalidExportError` with a validation report.
- Speed up repeated lookups by ID and reduce temporary allocations when
  combining classification and match results across slices.

### Examples, agent skill and dependencies

- Both example notebooks now download a sample with a readable TIFF under
  a new filename, leaving previously downloaded files untouched.
- Bundle the 0.2 agent skill. Interrupted installations can be retried, and
  failed updates attempt to restore the previous installation or report its backup.
- Require patched versions of the TIFF dependencies `numcodecs` and `ujson`,
  and exclude Zarr 3.5.0 to keep TIFF region reads working.
- Update filelock and use nbconvert 7.18.0 to remove Bleach from the documentation build.

- Render the documentation changelog from `CHANGELOG.md` so release status cannot drift.
- Require uv 0.13.4 or newer for development and CI (GHSA-hq85-5cpj-mr62).
- Update development and documentation dependencies to fix security advisories in certifi, urllib3, virtualenv, and tornado.
- Update the GitHub Actions used by CI and releases, and build published artifacts without the uv cache.
- Let the release workflow create its support labels.
- Require hatchling 1.27 or newer, below 2, to build the package.

## 0.1.0 — 2026-07-29

- Add safe reading and aggregate validation for NeuroQP v2 ZIP archives and extracted directories.
- Add typed navigation for projects, animals, slices, stainings, images, registration, classifications, and matches.
- Add lazy, pickle-disabled NumPy loading with scientific invariant checks.
- Add human-readable and JSON `validate` and `inspect` CLI commands.
- Add compact text and notebook representations for reader-bound objects and result containers.
- Add streaming artifacts, temporary path access, and large strip-based TIFF workflows.
- Add strict generated documentation, executable examples, and release automation.
