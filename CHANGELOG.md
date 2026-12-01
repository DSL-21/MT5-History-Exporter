# Changelog

## v1.0.1

- Pin NumPy to 1.26.4 to avoid the NumPy 2.x ABI incompatibility with the bundled MetaTrader5 native extension.
- Add CI checks for the Python dependency imports and the final one-file executable.
- Keep publishing the EXE and SHA-256 checksum as a single downloadable release asset pair.

## v1.0.0

- First packaged Windows x64 release.
- Bundled Python runtime and Python dependencies in a single-file executable.
- Added automated Windows build and SHA-256 checksum generation through GitHub Actions.
- Added repository documentation, MIT license, and Python/build artifact ignore rules.
- Preserved the existing MT5 export functionality.
