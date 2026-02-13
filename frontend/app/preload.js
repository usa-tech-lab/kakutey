"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
const electron_1 = require("electron");
electron_1.contextBridge.exposeInMainWorld('electron', {
    getAppVersion: () => electron_1.ipcRenderer.invoke('get-app-version'),
    openPath: (path) => electron_1.ipcRenderer.invoke('open-path', path),
});
//# sourceMappingURL=preload.js.map