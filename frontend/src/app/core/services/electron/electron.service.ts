import { Injectable } from '@angular/core';

// If you import a module but never use any of the imported values other than as TypeScript types,
// the resulting javascript file will look as if you never imported the module at all.
import { ipcRenderer, webFrame } from 'electron';
import * as childProcess from 'child_process';
import * as fs from 'fs';

@Injectable({
  providedIn: 'root'
})
export class ElectronService {
  get isElectron(): boolean {
    return !!(window && (window as any).electron);
  }

  get shell() {
    return {
      openPath: (path: string) => (window as any).electron.openPath(path)
    };
  }

  constructor() {
    if (this.isElectron) {
      console.log('Electron detected');
    }
  }
}
