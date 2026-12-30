"use strict";

const vscode = require("vscode");
const { LanguageClient, TransportKind } = require("vscode-languageclient/node");

let client;
async function activate(context) {
    const command = vscode.workspace.getConfiguration("larprog").get("compiler", "larc");
    const options = { command, args: ["lsp"], transport: TransportKind.stdio };
    client = new LanguageClient("larprog", "LarProg", options, {
        documentSelector: [{ language: "larprog", scheme: "file" }]
    });
    context.subscriptions.push(client);
    await client.start();
}

async function deactivate() {
    if (client) await client.stop();
}
module.exports = { activate, deactivate };
