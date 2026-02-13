import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { TranslateModule } from '@ngx-translate/core';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatCardModule } from '@angular/material/card';
import { ExportService } from '../../../core/services/export/export.service';
import { ElectronService } from '../../../core/services/electron/electron.service';
import { FiscalYearService } from '../../../core/services/fiscal-year/fiscal-year.service';

@Component({
  selector: 'app-export-page',
  standalone: true,
  imports: [
    CommonModule,
    TranslateModule,
    MatButtonModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatCardModule
  ],
  templateUrl: './export-page.component.html',
  styleUrls: ['./export-page.component.scss']
})
export class ExportPageComponent {
  isRunning = false;
  exportedPath: string | null = null;
  error: string | null = null;

  constructor(
    private exportService: ExportService,
    private electronService: ElectronService,
    private fiscalYearService: FiscalYearService
  ) {}

  onExecute() {
    this.isRunning = true;
    this.exportedPath = null;
    this.error = null;

    const currentYear = this.fiscalYearService.getCurrentYear();
    this.exportService.executeExport([currentYear]).subscribe({
      next: (res) => {
        this.isRunning = false;
        if (res.ok) {
          this.exportedPath = res.path;
        }
      },
      error: (err) => {
        this.isRunning = false;
        this.error = 'エクスポート中にエラーが発生しました。';
        console.error(err);
      }
    });
  }

  openFolder() {
    if (this.exportedPath && this.electronService.isElectron) {
      this.electronService.shell.openPath(this.exportedPath);
    }
  }
}
