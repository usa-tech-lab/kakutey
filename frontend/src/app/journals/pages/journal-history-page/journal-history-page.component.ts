import { Component, OnInit, inject, signal, computed } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatIconModule } from '@angular/material/icon';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { JournalService, Journal } from '../../../core/services/journal/journal.service';
import { AccountService } from '../../../core/services/account/account.service';
import { FiscalYearService } from '../../../core/services/fiscal-year/fiscal-year.service';
import { NotificationService } from '../../../core/services/notification/notification.service';
import { PdfPreviewDialogComponent } from '../../../shared/components/pdf-preview-dialog/pdf-preview-dialog.component';

@Component({
  selector: 'app-journal-history-page',
  standalone: true,
  imports: [CommonModule, FormsModule, MatFormFieldModule, MatInputModule, MatIconModule, MatDialogModule],
  template: `
    <div class="history-page">
      <div class="header-with-search">
        <div>
          <h2>仕訳履歴一括閲覧</h2>
          <p>システム内の全ての仕訳操作履歴を時系列で表示します。</p>
        </div>
        <div class="search-input-group">
          <input type="text" [ngModel]="searchTerm()" (ngModelChange)="searchTerm.set($event)" placeholder="履歴を検索（摘要、科目、金額など）">
          <span class="material-icons search-icon">search</span>
        </div>
      </div>

      <div class="table-container">
        <table class="history-table">
          <thead>
            <tr>
              <th>操作日時</th>
              <th>区分</th>
              <th>仕訳日</th>
              <th>摘要</th>
              <th>明細 (借方 / 貸方)</th>
              <th>リビジョン</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr *ngFor="let h of filteredHistory()" [class.deleted-row]="h.deleted_at">
              <td class="timestamp">{{ h.created_at | date:'yyyy/MM/dd HH:mm:ss' }}</td>
              <td>
                <span class="badge" [ngClass]="getActionClass(h)">
                  {{ getActionLabel(h) }}
                </span>
              </td>
              <td>{{ h.journal_date }}</td>
              <td>{{ h.description }}</td>
              <td>
                <div *ngFor="let line of h.lines" class="line-summary">
                  <small>{{ line.side === 'debit' ? '借' : '貸' }}:</small>
                  {{ accountsMap[line.account_id] || line.account_id }} 
                  <strong>{{ line.amount | number }}</strong>
                </div>
              </td>
              <td class="text-center">{{ h.revision }}</td>
              <td>
                <button *ngIf="h.evidence_ids.length > 0" (click)="previewEvidence(h)" class="btn-preview-mini">証跡</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  `,
  styles: [`
    .history-page {
      padding: 20px;
    }
    .header-with-search {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 20px;
    }
    .table-container {
      margin-top: 10px;
      overflow-x: auto;
      background: white;
      border-radius: 8px;
      box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    }
    .history-table {
      width: 100%;
      border-collapse: collapse;
      font-size: 14px;
    }
    .history-table th, .history-table td {
      padding: 12px;
      border-bottom: 1px solid #eee;
      text-align: left;
    }
    .history-table th {
      background: #f8f9fa;
      font-weight: 600;
    }
    .timestamp {
      white-space: nowrap;
      color: #666;
    }
    .line-summary {
      margin-bottom: 4px;
      line-height: 1.2;
    }
    .text-center { text-align: center; }
    .deleted-row {
      background-color: #fff5f5;
      color: #a00;
    }
    .badge {
      padding: 4px 8px;
      border-radius: 4px;
      font-size: 12px;
      font-weight: bold;
    }
    .badge-delete { background: #ffebee; color: #d32f2f; }
    .badge-create { background: #e3f2fd; color: #1976d2; }
    .badge-update { background: #fff3e0; color: #f57c00; }
    .btn-preview-mini {
      background: #27ae60;
      color: white;
      border: none;
      padding: 4px 8px;
      border-radius: 4px;
      font-size: 12px;
      cursor: pointer;
    }
  `]
})
export class JournalHistoryPageComponent implements OnInit {
  private journalService = inject(JournalService);
  private accountService = inject(AccountService);
  private fiscalYearService = inject(FiscalYearService);
  private notificationService = inject(NotificationService);
  private dialog = inject(MatDialog);

  private allHistory = signal<Journal[]>([]);
  searchTerm = signal<string>('');

  filteredHistory = computed(() => {
    const term = this.searchTerm().toLowerCase();
    const history = this.allHistory();
    if (!term) return history;

    return history.filter(h => {
      const desc = (h.description || '').toLowerCase();
      const date = (h.journal_date || '').toString();
      const lineMatch = h.lines.some(l => {
        const accName = (this.accountsMap[l.account_id] || '').toLowerCase();
        return accName.includes(term) || l.amount.toString().includes(term);
      });
      return desc.includes(term) || date.includes(term) || lineMatch;
    });
  });

  accountsMap: { [id: number]: string } = {};
  isClosed$ = this.fiscalYearService.isCurrentYearClosed$;

  ngOnInit(): void {
    this.accountService.getAccounts().subscribe(accs => {
      accs.forEach(a => this.accountsMap[a.entity_id] = a.name);
    });

    this.loadHistory();

    this.notificationService.on('journal_updated').subscribe(() => {
      this.loadHistory();
    });
  }

  loadHistory(): void {
    this.journalService.getAllHistory().subscribe(history => {
      this.allHistory.set(history);
    });
  }

  getActionLabel(h: Journal): string {
    if (h.deleted_at) return '削除';
    return h.revision === 1 ? '作成' : '更新';
  }

    getActionClass(h: Journal): string {

      if (h.deleted_at) return 'badge-delete';

      return h.revision === 1 ? 'badge-create' : 'badge-update';

    }

  

    previewEvidence(h: Journal): void {

      this.journalService.getEvidencePreview(h.entity_id).subscribe({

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

  