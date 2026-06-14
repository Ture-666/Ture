const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('electronAPI', {
  selectVideo: () => ipcRenderer.invoke('select-video'),
  processLocalVideo: (filePath, instruction) => ipcRenderer.invoke('process-local-video', { filePath, instruction }),
  processLocalSubtitles: (filePath) => ipcRenderer.invoke('process-local-subtitles', { filePath }),
  selectOutputDir: () => ipcRenderer.invoke('select-output-dir')
});
