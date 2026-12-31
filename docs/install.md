# LarProg preview SDK

The archive contains the native self-hosted compiler, support objects, standard
library, tool scripts and MIT license. It is a preview, with no stable ABI or
support period. Use the archive for your OS and CPU. Install Python 3.9+
and the backend listed in manifest.json. The installer checks its version.
Zig and Clang are external dependencies. Windows Clang requires the Windows
SDK and MSVC linker environment. Linux builds require a native linker and libc.

Verify the archive SHA-256 against the trusted build output before extraction.
Use Get-FileHash on Windows or sha256sum on Linux. An adjacent checksum alone
cannot establish who produced the archive.

From the extracted folder, use a new directory without administrator rights.

```sh
python install.py install "/path/to/larprog-preview"
python install.py install "/another/version" --backend "/path/to/zig"
```

Add the printed bin directory to PATH for the current shell. Try
`larc --version` and `larc run hello.larp` with the following source.

```larp
task main() -> i64 { show "Hello"; give 0; }
```

Keep the installation in place. Its configuration records absolute local
paths. Use a separate directory for an update, test your applications, then
switch PATH. Switch back to roll back. Remove the old PATH entry and run
`python install.py remove "/path/to/larprog-preview"` from the extracted
archive. Removal stops if files were added, changed or lost.

The binary SDK excludes the C seed and CTest suite. Use a source build for
`--compiler=c` and `larc test`. Optional features may require SQLite,
OpenCL, SDL2 or platform networking libraries. The compiler still reports
its development version. Refer to the manifest revision for build identity.
