import { Component, OnInit, inject, Input, Output, EventEmitter, ViewChildren, QueryList } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { DraftService, Draft, DraftCreate, DraftEntryRead } from '../../../core/services/draft/draft.service';
import { DraftEntryFormComponent } from '../draft-entry-form/draft-entry-form.component';

@Component({
  selector: 'app-draft-editor',
  standalone: true,
  imports: [CommonModule, FormsModule, DraftEntryFormComponent],
  templateUrl: './draft-editor.component.html',
  styleUrls: ['./draft-editor.component.scss']
})
export class DraftEditorComponent implements OnInit {
  private draftService = inject(DraftService);

  @Input() draftId: number | null = null;
  @Output() back = new EventEmitter<void>();
  @Output() confirmed = new EventEmitter<void>();

  @ViewChildren(DraftEntryFormComponent) entryForms!: QueryList<DraftEntryFormComponent>;

  title: string = '';
  description: string = '';
  entries: DraftEntryRead[] = [];
  saving = false;
  confirming = false;

  ngOnInit(): void {
    if (this.draftId) {
      this.draftService.getDraft(this.draftId).subscribe(draft => {
        this.title = draft.title;
        this.description = draft.description || '';
        this.entries = draft.entries;
      });
    } else {
      this.entries = [];
    }
  }

  addEntry(): void {
    this.entries.push({
      id: 0,
      journal_date: new Date().toISOString().substring(0, 10),
      description: undefined,
      sort_order: this.entries.length,
      lines: [],
      evidence_ids: [],
      is_balanced: false
    });
  }

  removeEntry(index: number): void {
    this.entries.splice(index, 1);
  }

  private collectFormData(): DraftCreate {
    const forms = this.entryForms.toArray();
    return {
      title: this.title,
      description: this.description || undefined,
      entries: forms.map((f, i) => ({ ...f.getValue(), sort_order: i }))
    };
  }

  onSave(): void {
    if (!this.title.trim()) {
      alert('タイトルを入力してください。');
      return;
    }
    this.saving = true;
    const data = this.collectFormData();

    const req = this.draftId
      ? this.draftService.updateDraft(this.draftId, data)
      : this.draftService.createDraft(data);

    req.subscribe({
      next: (draft) => {
        this.draftId = draft.id;
        this.saving = false;
        alert('下書きを保存しました。');
      },
      error: (err) => {
        this.saving = false;
        alert('保存エラー: ' + (err.error?.detail || err.message));
      }
    });
  }

  onConfirm(): void {
    if (!this.draftId) {
      alert('先に保存してください。');
      return;
    }
    if (!confirm('この下書きの全仕訳を確定しますか？\n確定後、下書きは自動的に削除されます。')) {
      return;
    }
    // 最新状態を保存してから確定
    this.saving = true;
    const data = this.collectFormData();
    this.draftService.updateDraft(this.draftId, data).subscribe({
      next: () => {
        this.saving = false;
        this.confirming = true;
        this.draftService.confirmDraft(this.draftId!).subscribe({
          next: (result) => {
            this.confirming = false;
            alert(`${result.confirmed_count}件の仕訳を確定しました。`);
            this.confirmed.emit();
          },
          error: (err) => {
            this.confirming = false;
            alert('確定エラー:\n' + (err.error?.detail || err.message));
          }
        });
      },
      error: (err) => {
        this.saving = false;
        alert('保存エラー: ' + (err.error?.detail || err.message));
      }
    });
  }

  onBack(): void {
    this.back.emit();
  }
}
