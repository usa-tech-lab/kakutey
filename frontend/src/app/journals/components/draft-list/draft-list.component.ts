import { Component, OnInit, inject, Output, EventEmitter, signal, computed } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { merge, of, switchMap } from 'rxjs';
import { DraftService, DraftListItem } from '../../../core/services/draft/draft.service';
import { NotificationService } from '../../../core/services/notification/notification.service';

@Component({
  selector: 'app-draft-list',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './draft-list.component.html',
  styleUrls: ['./draft-list.component.scss']
})
export class DraftListComponent implements OnInit {
  private draftService = inject(DraftService);
  private notificationService = inject(NotificationService);

  @Output() editDraft = new EventEmitter<number>();
  @Output() newDraft = new EventEmitter<void>();
  @Output() confirmed = new EventEmitter<void>();

  private allDrafts = signal<DraftListItem[]>([]);
  searchTerm = signal<string>('');

  filteredDrafts = computed(() => {
    const term = this.searchTerm().toLowerCase();
    const drafts = this.allDrafts();
    if (!term) return drafts;
    return drafts.filter(d =>
      d.title.toLowerCase().includes(term) ||
      (d.description || '').toLowerCase().includes(term)
    );
  });

  ngOnInit(): void {
    merge(
      of(void 0),
      this.notificationService.on('draft_updated')
    ).pipe(
      switchMap(() => this.draftService.getDrafts())
    ).subscribe(drafts => this.allDrafts.set(drafts));
  }

  loadDrafts(): void {
    this.draftService.getDrafts().subscribe(drafts => this.allDrafts.set(drafts));
  }

  onNewDraft(): void {
    this.newDraft.emit();
  }

  onEditDraft(id: number): void {
    this.editDraft.emit(id);
  }

  onDeleteDraft(id: number): void {
    if (confirm('この下書きを削除しますか？')) {
      this.draftService.deleteDraft(id).subscribe(() => this.loadDrafts());
    }
  }

  onConfirmDraft(id: number): void {
    if (confirm('この下書きの全仕訳を確定しますか？')) {
      this.draftService.confirmDraft(id).subscribe({
        next: (result) => {
          alert(`${result.confirmed_count}件の仕訳を確定しました。`);
          this.loadDrafts();
          this.confirmed.emit();
        },
        error: (err) => alert('確定エラー:\n' + (err.error?.detail || err.message))
      });
    }
  }

  formatDate(dateStr: string): string {
    const d = new Date(dateStr);
    return `${d.getFullYear()}/${String(d.getMonth() + 1).padStart(2, '0')}/${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  }
}
