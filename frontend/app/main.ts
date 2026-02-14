import { app, BrowserWindow, screen, ipcMain, shell } from 'electron';
import * as path from 'path';
import * as fs from 'fs';
import { spawn, ChildProcess } from 'child_process';
import treeKill = require('tree-kill');

let win: BrowserWindow | null = null;
let backendProcess: ChildProcess | null = null;
const args = process.argv.slice(1),
  serve = args.some(val => val === '--serve');

function startBackend() {
  let dataDir: string;

  if (serve) {
    // In development, use the backend directory within the project
    dataDir = path.join(__dirname, '../../backend');
  } else {
    // In production, use the standard application data folder
    const userDataPath = app.getPath('userData');
    dataDir = path.join(userDataPath, 'data');
    if (!fs.existsSync(dataDir)) {
      fs.mkdirSync(dataDir, { recursive: true });
    }
  }

  const env = {
    ...process.env,
    KAKUTEY_DATA_DIR: dataDir,
    PYTHONUNBUFFERED: '1'
  };

  if (serve) {
    const backendDir = path.join(__dirname, '../../backend');
    console.log('Starting backend (dev) in:', backendDir);
    backendProcess = spawn('uv', ['run', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', '8000'], {
      cwd: backendDir,
      shell: true,
      env: env
    });
  } else {
    // In production, the backend binary is in the resources folder
    let backendBin = path.join(process.resourcesPath, 'bin', 'kakutey-backend');
    if (process.platform === 'win32') {
      backendBin += '.exe';
    }

    console.log('Starting backend (prod):', backendBin);
    backendProcess = spawn(backendBin, [], {
      env: env
    });
  }

  backendProcess.stdout?.on('data', (data) => {
    console.log(`Backend: ${data}`);
  });

  backendProcess.stderr?.on('data', (data) => {
    console.error(`Backend Error: ${data}`);
  });

  backendProcess.on('close', (code) => {
    console.log(`Backend process exited with code ${code}`);
  });
}

function createWindow(): BrowserWindow {

  const size = screen.getPrimaryDisplay().workAreaSize;

  // Create the browser window.
  const iconPath = serve
    ? path.join(__dirname, '../src/assets/icons/favicon.512x512.png')
    : path.join(__dirname, '../dist/browser/assets/icons/favicon.512x512.png');

  win = new BrowserWindow({
    x: 0,
    y: 0,
    width: size.width,
    height: size.height,
    icon: iconPath,
    webPreferences: {
      nodeIntegration: false,
      allowRunningInsecureContent: serve,
      contextIsolation: true,
      webSecurity: !serve,
      preload: path.join(__dirname, 'preload.js')
    },
  });

  if (serve) {
    import('electron-debug').then(debug => {
      debug.default({ isEnabled: true, showDevTools: true });
    });

    import('electron-reloader').then(reloader => {
      const reloaderFn = (reloader as any).default || reloader;
      reloaderFn(module);
    });
    win.loadURL('http://localhost:4200');
  } else {
    // Path when running electron executable
    let pathIndex = './browser/index.html';

    if (fs.existsSync(path.join(__dirname, '../dist/browser/index.html'))) {
      // Path when running electron in local folder
      pathIndex = '../dist/browser/index.html';
    }

    const fullPath = path.join(__dirname, pathIndex);
    const url = `file://${path.resolve(fullPath).replace(/\\/g, '/')}`;
    win.loadURL(url);
  }

  // Emitted when the window is closed.
  win.on('closed', () => {
    // Dereference the window object, usually you would store window
    // in an array if your app supports multi windows, this is the time
    // when you should delete the corresponding element.
    win = null;
  });

  return win;
}

try {
  // This method will be called when Electron has finished
  // initialization and is ready to create browser windows.
  // Some APIs can only be used after this event occurs.
  // Added 400 ms to fix the black background issue while using transparent window. More detais at https://github.com/electron/electron/issues/15947
  app.on('ready', () => {
    if (process.platform === 'darwin' && app.dock) {
      const dockIcon = serve
        ? path.join(__dirname, '../src/assets/icons/favicon.512x512.png')
        : path.join(__dirname, '../dist/browser/assets/icons/favicon.512x512.png');
      app.dock.setIcon(dockIcon);
    }
    startBackend();
    setTimeout(createWindow, 400);
  });

  // Quit when all windows are closed.
  app.on('window-all-closed', () => {
    // On OS X it is common for applications and their menu bar
    // to stay active until the user quits explicitly with Cmd + Q
    if (process.platform !== 'darwin') {
      app.quit();
    }
  });

  app.on('will-quit', () => {
    if (backendProcess && backendProcess.pid) {
      console.log('Killing backend process tree...');
      treeKill(backendProcess.pid);
    }
  });

  app.on('activate', () => {
    // On OS X it's common to re-create a window in the app when the
    // dock icon is clicked and there are no other windows open.
    if (win === null) {
      createWindow();
    }
  });

  ipcMain.handle('get-app-version', () => app.getVersion());
  ipcMain.handle('open-path', (_, path) => shell.openPath(path));

} catch (e) {
  // Catch Error
  // throw e;
}
