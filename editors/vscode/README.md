# LarProg for Visual Studio Code

Open a `.larp` or `.lar` source file to start `larc lsp`. The extension uses
stdio for local communication. It provides syntax highlighting, completion,
hover information, document symbols, go to definition and compiler diagnostics.

Use **Shift+F12** for references. The server checks imports with the compiler
and looks for users of public declarations in open files and workspace roots.
Unsaved buffers take precedence over disk contents. Files under build output,
dependency caches and invalid import graphs may be missing from results.
Use **F2** on a
local variable, function parameter or match payload to rename it. The server
uses the compiler's declaration IDs for the latest checked buffer. It checks
the edited buffer again before returning the edits and rejects a rename if
any identifier would resolve to a different declaration. This includes uses
inside nested closures. An invalid document disables these operations until
it passes checking. Cross-file rename is unavailable.

Build LarProg first and put the directory containing `larc` on PATH. Alternatively,
set `larprog.compiler` in your user settings to the absolute path of the driver.
Keep `larc.paths` and `larc-check` next to it.

From this directory, run `npm ci --ignore-scripts` and `npx @vscode/vsce package`.
Use **Extensions → Install from VSIX** to install the resulting file locally.

The server checks unsaved buffers in a temporary sibling file and removes it
after checking. Open a writable source directory. Qualified completion uses
the declarations of directly imported files. Full-text synchronization is used.
The server ignores repeated or older document versions until the file is
closed and reopened. Completion, hover and go to definition skip comments,
quoted text and character literals, including unfinished literals while typing.

**Format Document** runs `larc fmt` on the in-memory buffer. The server
returns whitespace edits in UTF-16 coordinates and preserves existing line
endings. Formatting leaves the document untouched if the compiler fails or
changes non-whitespace content. Saving remains under editor control.
