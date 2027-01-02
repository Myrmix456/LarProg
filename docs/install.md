# LarProg preview SDK

The archive contains the native self-hosted compiler, support objects, standard
library, tool scripts and MIT license. It is a preview, with no stable ABI or
support period. Use the archive for your OS and CPU. Install Python 3.9+
and the backend listed in manifest.json. The installer checks its version.
Zig and Clang are external dependencies. Windows Clang requires the Windows
SDK and MSVC linker environment. Linux builds require a native linker and libc.

Stage 4 records the clean source revision, target host, compiler and
backend versions, installer digest and support object digests. Both drivers
and CMake must agree on the version. The build generates
`sdk-objects.txt` from its runtime targets. Both Stage 4 trees must have
exactly those objects with matching SHA-256 digests. If you have stale
objects from an older checkout, configure a new build directory. An exported or modified tree can run the
verification suite but its report cannot be packaged as a verified preview.
Regenerate older reports before packaging. The installer cross-checks this
identity against the preview manifest. This checks consistency within the
bundle. Authenticity still requires a trusted digest or signature.

Verify the archive SHA-256 against the trusted build output before extraction.
Use Get-FileHash on Windows or sha256sum on Linux. An adjacent checksum alone
cannot establish who produced the archive.

From the extracted folder, use a new directory without administrator rights.

```sh
python install.py install "/path/to/larprog-preview"
python install.py verify "/path/to/larprog-preview"
python install.py install "/another/version" --backend "/path/to/zig"
```

Installation compiles and runs a program using `std.math` in a temporary
directory with the requested installation basename before moving the SDK into
place. The acceptance test repeats the import at the final location in a
directory with spaces, Cyrillic and a supplementary Unicode character.
Windows uses wide filesystem and process APIs in the native driver. For a
source build keep the C17 seed and its inputs in a path representable by
the system code page. Windows path length and backend limits still apply. Keep the matching extracted
archive for verification and removal. `verify` compares the installed files
with the manifest and checks the local configuration, Python and backend
executable hashes recorded at installation. It also checks the report and
compiler hashes for archives built with Stage 4 evidence. Run it again after
upgrading the machine. Reinstall into another directory if a tool has changed.
This procedure assumes a trusted archive and a private installation directory.
It cannot authenticate the local receipt or detect changes to external
libraries, SDK headers or the linker's environment.

Add the printed bin directory to PATH for the current shell. Try
`larc --version` and `larc run hello.larp` with the following source.

```larp
task main() -> i64 { show "Hello"; give 0; }
```

Keep the installation in place. Its configuration records absolute local
paths. Use a separate directory for an update, test your applications, then
switch PATH. Switch back to roll back. Remove the old PATH entry and run
`python install.py remove "/path/to/larprog-preview"` from the extracted
archive. Removal checks the installed file list against that release and
stops if files were added, changed or lost, or if links are present. Extra
empty directories are preserved. Avoid concurrent changes during removal.

To repeat the SDK acceptance test on another host without a checkout, verify
the ZIP against a trusted SHA-256 first. Keep its original name and adjacent
`.zip.sha256` file. From the extracted directory, run the following command.

```sh
python -I verify_sdk.py "/path/to/larprog-preview-REVISION-PLATFORM.zip"
```

Set `LARPROG_SDK_BACKEND` to an absolute backend path for this test if the
version on PATH differs. The test only installs into temporary directories.
It checks two installations side by side, rollback, compilation, linting,
formatting, a C bridge, LSP initialization and shutdown, a locked offline
workspace with a local dependency, corrupt files, relocation and safe removal.

The binary SDK excludes the C seed and CTest suite. Use a source build for
`--compiler=c` and `larc test`. Optional features may require SQLite,
OpenCL, SDL2 or platform networking libraries. The compiler still reports
its development version. Refer to the manifest revision for build identity.
