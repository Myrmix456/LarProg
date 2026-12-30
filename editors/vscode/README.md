# LarProg for Visual Studio Code

Open a `.larp` or `.lar` source file to start `larc lsp`. The extension uses
stdio for local communication. It provides syntax highlighting, completion,
hover information, document symbols, go to definition and compiler diagnostics.

Build LarProg first and put the directory containing `larc` on PATH. Alternatively,
set `larprog.compiler` in your user settings to the absolute path of the driver.
Keep `larc.paths` and `larc-check` next to it.

From this directory, run `npm ci --ignore-scripts` and `npx @vscode/vsce package`.
Use **Extensions → Install from VSIX** to install the resulting file locally.

The server checks unsaved buffers in a temporary sibling file and removes it
after checking. Open a writable source directory. Qualified completion uses
the declarations of directly imported files. Full-text synchronization is used.
