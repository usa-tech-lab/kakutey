import { Component, Inject, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatDialogModule, MAT_DIALOG_DATA, MatDialogRef } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { DomSanitizer, SafeResourceUrl } from '@angular/platform-browser';

@Component({
  selector: 'app-pdf-preview-dialog',
  standalone: true,
  imports: [CommonModule, MatDialogModule, MatButtonModule, MatIconModule],
  template: `
    <div class="dialog-container">
      <div class="dialog-header">
        <h2 mat-dialog-title>証跡プレビュー</h2>
        <button mat-icon-button (click)="dialogRef.close()">
          <mat-icon>close</mat-icon>
        </button>
      </div>
      <mat-dialog-content>
        <div class="pdf-container" *ngIf="pdfUrl">
          <iframe [src]="pdfUrl" width="100%" height="100%" frameborder="0"></iframe>
        </div>
        <div class="error-container" *ngIf="!pdfUrl">
          <p>プレビューの読み込みに失敗しました。</p>
        </div>
      </mat-dialog-content>
    </div>
  `,
  styles: [`
    .dialog-container {
      display: flex;
      flex-direction: column;
      height: 90vh;
      width: 80vw;
      max-width: 1000px;
    }
    .dialog-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 0 16px;
    }
    mat-dialog-content {
      flex: 1;
      padding: 0;
      overflow: hidden;
    }
    .pdf-container {
      width: 100%;
      height: 100%;
    }
    .error-container {
      display: flex;
      justify-content: center;
      align-items: center;
      height: 100%;
    }
    h2 { margin: 0; }
  `]
})
export class PdfPreviewDialogComponent implements OnInit {
  pdfUrl: SafeResourceUrl | null = null;

  constructor(
    public dialogRef: MatDialogRef<PdfPreviewDialogComponent>,
    @Inject(MAT_DIALOG_DATA) public data: { blob: Blob },
    private sanitizer: DomSanitizer
  ) {}

  ngOnInit(): void {
    if (this.data.blob) {
      const url = URL.createObjectURL(this.data.blob);
      this.pdfUrl = this.sanitizer.bypassSecurityTrustResourceUrl(url);
    }
  }
}
