import { Component, OnInit, inject, Output, EventEmitter, signal, computed } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatIconModule } from '@angular/material/icon';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { JournalService, Journal } from '../../../core/services/journal/journal.service';
import { FiscalYearService, FiscalYear } from '../../../core/services/fiscal-year/fiscal-year.service';
import { AccountService, Account } from '../../../core/services/account/account.service';
import { NotificationService } from '../../../core/services/notification/notification.service';
import { switchMap, combineLatest, of, map, merge, startWith } from 'rxjs';
import { PdfPreviewDialogComponent } from '../../../shared/components/pdf-preview-dialog/pdf-preview-dialog.component';

@Component({
  selector: 'app-journal-list',
  standalone: true,
  imports: [CommonModule, FormsModule, MatFormFieldModule, MatInputModule, MatIconModule, MatDialogModule, MatButtonModule],
  templateUrl: './journal-list.component.html',
  styleUrls: ['./journal-list.component.scss']
})
export class JournalListComponent implements OnInit {
  private journalService = inject(JournalService);
  private fiscalYearService = inject(FiscalYearService);
  private accountService = inject(AccountService);
  private notificationService = inject(NotificationService);
  private dialog = inject(MatDialog);

  @Output() edit = new EventEmitter<Journal>();

  private allJournals = signal<Journal[]>([]);
  searchTerm = signal<string>('');
  loadingEvidenceId = signal<number | null>(null);

  filteredJournals = computed(() => {
    const term = this.searchTerm().toLowerCase();
    const journals = this.allJournals();
    if (!term) return journals;

    return journals.filter(j => {
      const desc = (j.description || '').toLowerCase();
      const date = (j.journal_date || '').toString();
      const lineMatch = j.lines.some(l => {
        const accName = (this.accountsMap[l.account_id] || '').toLowerCase();
        return accName.includes(term) || l.amount.toString().includes(term);
      });
      return desc.includes(term) || date.includes(term) || lineMatch;
    });
  });

  accountsMap: { [id: number]: string } = {};
  selectedHistory: Journal[] | null = null;
  selectedEntityId: number | null = null;
  isClosed$ = this.fiscalYearService.isCurrentYearClosed$;

  getLinePairs(j: Journal): { debit?: any, credit?: any }[] {
    const debits = j.lines.filter(l => l.side === 'debit');
    const credits = j.lines.filter(l => l.side === 'credit');
    const pairs: { debit?: any, credit?: any }[] = [];
    const max = Math.max(debits.length, credits.length);
    for (let i = 0; i < max; i++) {
      pairs.push({
        debit: debits[i] || null,
        credit: credits[i] || null
      });
    }
    return pairs;
  }

  ngOnInit(): void {
    this.accountService.getAccounts().subscribe(accs => {
      accs.forEach(a => this.accountsMap[a.entity_id] = a.name);
    });

    merge(
      combineLatest([
        this.fiscalYearService.currentYear$,
        this.fiscalYearService.fiscalYearInfo$
      ]),
      this.notificationService.on('journal_updated').pipe(
        switchMap(() => combineLatest([
          this.fiscalYearService.currentYear$,
          this.fiscalYearService.fiscalYearInfo$
        ]))
      )
    ).pipe(
      switchMap(([year, info]) => {
        if (!info) return of([]);
        const fy = info.available_years.find((y: FiscalYear) => y.year === year);
        if (!fy) return of([]);
        return this.journalService.getJournals(fy.start_date, fy.end_date);
      })
    ).subscribe(journals => {
      this.allJournals.set(journals);
    });
  }

  deleteJournal(entityId: number): void {
    if (confirm('この仕訳を削除しますか？')) {
      this.journalService.deleteJournal(entityId).subscribe();
    }
  }

  editJournal(j: Journal): void {
    this.edit.emit(j);
  }

  viewHistory(j: Journal): void {
    this.selectedEntityId = j.entity_id;
    this.journalService.getHistory(j.entity_id).subscribe(history => {
      this.selectedHistory = history;
    });
  }

  restore(rev: number): void {

    if (confirm(`リビジョン ${rev} の内容で復元しますか？`)) {

      this.journalService.restoreJournal(this.selectedEntityId!, rev).subscribe(() => {

        alert('復元しました');

        this.selectedHistory = null;

      });

    }

  }



  previewEvidence(j: Journal): void {
    if (this.loadingEvidenceId()) return;
    this.loadingEvidenceId.set(j.entity_id);
    this.journalService.getEvidencePreview(j.entity_id).subscribe({
      next: (blob) => {
        this.dialog.open(PdfPreviewDialogComponent, {
          data: { blob },
          maxWidth: '90vw',
          maxHeight: '95vh'
        });
        this.loadingEvidenceId.set(null);
      },
      error: (err) => {
        console.error('Failed to load evidence preview', err);
        alert('証跡のプレビュー取得に失敗しました。');
        this.loadingEvidenceId.set(null);
      }
    });
  }

}
