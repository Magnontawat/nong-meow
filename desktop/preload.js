const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('meow', {
  onPose: (handler) => ipcRenderer.on('pose', (_event, pose) => handler(pose)),
  onOpenMenu: (handler) => ipcRenderer.on('open-menu', () => handler()),
  command: (name, value) => ipcRenderer.send('command', name, value),
  solid: (solid) => ipcRenderer.send('solid', solid),
  quit: () => ipcRenderer.send('quit'),
});
