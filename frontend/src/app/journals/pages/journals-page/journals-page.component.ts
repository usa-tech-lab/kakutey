import { Component, ViewChild, ElementRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { JournalFormComponent } from '../../components/journal-form/journal-form.component';
import { JournalListComponent } from '../../components/journal-list/journal-list.component';
import { DraftListComponent } from '../../components/draft-list/draft-list.component';
import { DraftEditorComponent } from '../../components/draft-editor/draft-editor.component';

@Component({
  selector: 'app-journals-page',
  standalone: true,
  imports: [CommonModule, JournalFormComponent, JournalListComponent, DraftListComponent, DraftEditorComponent],
  template: `
    <div class="journals-page">
      <div class="tab-bar">
        <button [class.active]="activeTab === 'journals'" (click)="switchTab('journals')">仕訳入力</button>
        <button [class.active]="activeTab === 'drafts'" (click)="switchTab('drafts')">下書き</button>
      </div>

      <div *ngIf="activeTab === 'journals'">
        <div #formArea>
          <app-journal-form [editData]="editingJournal"></app-journal-form>
        </div>
        <hr>
        <app-journal-list (edit)="onEditRequest($event)"></app-journal-list>
      </div>

      <div *ngIf="activeTab === 'drafts'">
        <app-draft-list
          *ngIf="editingDraftId === undefined"
          (editDraft)="onEditDraft($event)"
          (newDraft)="onNewDraft()"
          (confirmed)="onDraftConfirmed()">
        </app-draft-list>
        <app-draft-editor
          *ngIf="editingDraftId !== undefined"
          [draftId]="editingDraftId"
          (back)="onDraftBack()"
          (confirmed)="onDraftConfirmed()">
        </app-draft-editor>
      </div>
    </div>
  `,
  styles: [`
    .journals-page {
      display: flex;
      flex-direction: column;
      gap: 20px;
    }
    .tab-bar {
      display: flex;
      gap: 4px;
      border-bottom: 2px solid #e0e0e0;
      padding-bottom: 0;

      button {
        padding: 10px 24px;
        border: none;
        background: transparent;
        cursor: pointer;
        font-size: 0.95rem;
        font-weight: 600;
        color: #999;
        border-bottom: 3px solid transparent;
        margin-bottom: -2px;
        transition: all 0.2s;

        &:hover {
          color: #555;
        }

        &.active {
          color: #5c6bc0;
          border-bottom-color: #5c6bc0;
        }
      }
    }
    hr {
      border: 0;
      border-top: 1px solid #ddd;
      margin: 10px 0;
    }
  `]
})
export class JournalsPageComponent {
  @ViewChild(JournalFormComponent) formComponent!: JournalFormComponent;
  @ViewChild('formArea') formArea!: ElementRef;
  @ViewChild(DraftListComponent) draftList!: DraftListComponent;

  activeTab: 'journals' | 'drafts' = 'journals';
  editingJournal: any = null;
  editingDraftId: number | undefined = undefined;

  switchTab(tab: 'journals' | 'drafts'): void {
    this.activeTab = tab;
    if (tab === 'drafts') {
      this.editingDraftId = undefined;
    }
  }

  onEditRequest(j: any) {
    this.editingJournal = j;
    setTimeout(() => {
      if (this.formComponent) {
        this.formComponent.loadEditData(j);
        this.formArea.nativeElement.scrollIntoView({ behavior: 'smooth', block: 'start' });
        this.formComponent.focusForm();
      }
    }, 50);
  }

  onEditDraft(id: number): void {
    this.editingDraftId = id;
  }

  onNewDraft(): void {
    this.editingDraftId = null as any;
  }

  onDraftBack(): void {
    this.editingDraftId = undefined;
    setTimeout(() => {
      if (this.draftList) {
        this.draftList.loadDrafts();
      }
    }, 50);
  }

  onDraftConfirmed(): void {
    this.editingDraftId = undefined;
    this.activeTab = 'journals';
  }
}
