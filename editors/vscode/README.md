# LarProg for Visual Studio Code

Open a `.larp` or `.lar` source file to start `larc lsp`. The extension uses
stdio for local communication. It provides syntax highlighting, completion,
hover information, document symbols, go to definition and compiler diagnostics.

Use **Shift+F12** for references. The server checks imports with the compiler
and looks for users of public declarations in open files and workspace roots.
Unsaved buffers take precedence over disk contents. Files under build output,
dependency caches and invalid import graphs may be missing from results.

Use **F2** on a declaration or use of a local variable, parameter or match
payload. Within an open workspace you can also rename public tasks, records,
choices, traits and constants across modules. For example, renaming
`api::current()` updates the declaration and calls through other import
aliases. The server gathers compiler-resolved references, checks the proposed
edits together in temporary copies and compares declaration IDs before and
after each check. It rejects name capture, ambiguous references across import
roots, invalid candidate importers and public edits outside the workspace.

Review the edits before applying them. The search covers open buffers and
workspace source files, skips build directories, caches and symlinks, and
does not discover downstream projects outside the workspace. The server
does not rename the application entry point, foreign symbols, std exports,
import aliases or fields. Version-aware clients receive document versions
for open files. The server checks closed files for changes before replying,
but cannot detect subsequent edits by another process.

Build LarProg first and put the directory containing `larc` on PATH. Alternatively,
set `larprog.compiler` in your user settings to the absolute path of the driver.
Keep `larc.paths` and `larc-check` next to it.

From this directory, run `npm ci --ignore-scripts` and `npx @vscode/vsce package`.
Use **Extensions → Install from VSIX** to install the resulting file locally.

The server checks unsaved buffers in a temporary import tree. Formatting
requires a writable source directory for a temporary sibling. Qualified completion uses
the declarations of directly imported files. Full-text synchronization is used.
The server ignores repeated or older document versions until the file is
closed and reopened. Completion, hover and go to definition skip comments,
quoted text and character literals, including unfinished literals while typing.

**Format Document** runs `larc fmt` on the in-memory buffer. The server
returns whitespace edits in UTF-16 coordinates and preserves existing line
endings. Formatting leaves the document untouched if the compiler fails or
changes non-whitespace content. Saving remains under editor control.
