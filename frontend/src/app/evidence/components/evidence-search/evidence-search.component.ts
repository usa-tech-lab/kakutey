import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { APP_CONFIG } from '../../../../environments/environment';
import { EvidenceService, Evidence } from '../../../core/services/evidence/evidence.service';
import { NotificationService } from '../../../core/services/notification/notification.service';
import { RouterModule } from '@angular/router';
import { PdfPreviewDialogComponent } from '../../../shared/components/pdf-preview-dialog/pdf-preview-dialog.component';

@Component({
  selector: 'app-evidence-search',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterModule, MatDialogModule],
  templateUrl: './evidence-search.component.html',
  styleUrls: ['./evidence-search.component.scss']
})
export class EvidenceSearchComponent implements OnInit {
  public evidenceService = inject(EvidenceService);
  private http = inject(HttpClient);
  private notificationService = inject(NotificationService);
  private dialog = inject(MatDialog);

  searchTag = '';
  searchName = '';
  results: Evidence[] = [];
  availableTags: string[] = [];
  selectedEvidence: any = null;

  ngOnInit(): void {
    this.loadTags();
    this.search();

    this.notificationService.on('evidence_updated').subscribe(() => {
      this.search();
      this.loadTags();
    });
  }

  loadTags(): void {
    this.evidenceService.getTags().subscribe(tags => this.availableTags = tags);
  }

  search(): void {
    this.evidenceService.searchEvidence(this.searchTag, this.searchName).subscribe(res => {
      this.results = res;
    });
  }

  addTag(ev: Evidence, tagName: string): void {
    if (!tagName) return;
    this.evidenceService.addTag(ev.entity_id, tagName).subscribe(() => {
      this.search(); // Reload
      this.loadTags();
    });
  }

  viewDetail(ev: Evidence): void {
    this.http.get<any>(`${APP_CONFIG.apiUrl}/evidence/${ev.entity_id}`).subscribe(res => {
      this.selectedEvidence = res;
    });
  }

  previewEvidence(ev: Evidence): void {
    this.evidenceService.getEvidencePreview(ev.entity_id).subscribe({
      next: (blob) => {
        this.dialog.open(PdfPreviewDialogComponent, {
          data: { blob },
          maxWidth: '90vw',
          maxHeight: '95vh'
        });
      },
      error: (err) => {
        console.error('Failed to load evidence preview', err);
        alert('証跡のプレビュー取得に失敗しました。');
      }
    });
  }
}