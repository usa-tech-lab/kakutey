import { Component, OnInit, inject, Input, Output, EventEmitter } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormGroup, FormArray, Validators, ReactiveFormsModule, FormsModule } from '@angular/forms';
import { MatAutocompleteModule } from '@angular/material/autocomplete';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatIconModule } from '@angular/material/icon';
import { AccountService, Account } from '../../../core/services/account/account.service';
import { EvidenceService, Evidence } from '../../../core/services/evidence/evidence.service';
import { DraftEntry, DraftEntryRead } from '../../../core/services/draft/draft.service';
import { Observable, map, startWith } from 'rxjs';

@Component({
  selector: 'app-draft-entry-form',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule, FormsModule, MatAutocompleteModule, MatFormFieldModule, MatInputModule, MatIconModule],
  templateUrl: './draft-entry-form.component.html',
  styleUrls: ['./draft-entry-form.component.scss']
})
export class DraftEntryFormComponent implements OnInit {
  private fb = inject(FormBuilder);
  private accountService = inject(AccountService);
  private evidenceService = inject(EvidenceService);

  @Input() entryData: DraftEntryRead | null = null;
  @Input() entryIndex: number = 0;
  @Output() remove = new EventEmitter<void>();

  entryForm!: FormGroup;
  allAccounts: Account[] = [];
  rawAccounts: Account[] = [];
  filteredAccounts: Observable<Account[]>[] = [];
  uploadedEvidences: Evidence[] = [];
  isDragging = false;

  ngOnInit(): void {
    this.initForm();
    this.accountService.getAccounts().subscribe(accs => {
      this.rawAccounts = accs;
      this.allAccounts = accs.filter(a => a.is_abstract !== 1);
      if (this.entryData) {
        this.loadEntryData(this.entryData);
      }
      this.updateAllFilters();
    });
  }

  loadEntryData(data: DraftEntryRead): void {
    this.entryForm.patchValue({
      date: data.journal_date,
      description: data.description
    });

    while (this.lines.length) this.lines.removeAt(0);
    this.filteredAccounts = [];

    data.lines.forEach((l, i) => {
      const g = this.createLine(l.side);
      const acc = this.allAccounts.find(a => a.entity_id === l.account_id);
      g.patchValue({ ...l, account_search: acc });
      this.lines.push(g);
      this.setupFilter(i);
    });

    this.uploadedEvidences = [];
    if (data.evidence_ids && data.evidence_ids.length > 0) {
      data.evidence_ids.forEach(id => {
        this.evidenceService.getEvidence(id).subscribe({
          next: (ev) => {
            this.uploadedEvidences.push(ev);
            this.entryForm.get('evidence_ids')?.setValue(this.uploadedEvidences.map(e => e.entity_id));
          },
          error: (err) => console.error(`Failed to load evidence ${id}`, err)
        });
      });
    }
  }

  initForm(): void {
    this.entryForm = this.fb.group({
      date: [new Date().toISOString().substring(0, 10), Validators.required],
      description: [''],
      lines: this.fb.array([
        this.createLine('debit'),
        this.createLine('credit')
      ]),
      evidence_ids: [[]]
    });
    this.uploadedEvidences = [];
  }

  createLine(side: 'debit' | 'credit'): FormGroup {
    return this.fb.group({
      side: [side, Validators.required],
      account_id: [null],
      account_search: [''],
      amount: [0, [Validators.required, Validators.min(0)]]
    });
  }

  updateAllFilters(): void {
    this.filteredAccounts = [];
    this.lines.controls.forEach((_, i) => this.setupFilter(i));
  }

  setupFilter(index: number): void {
    const control = this.lines.at(index).get('account_search');
    if (control) {
      this.filteredAccounts[index] = control.valueChanges.pipe(
        startWith(''),
        map(value => this._filter(value || ''))
      );
    }
  }

  private _filter(value: string | Account): Account[] {
    const filterValue = typeof value === 'string' ? value.toLowerCase() : '';
    if (!filterValue && typeof value === 'string') return this.allAccounts;
    if (typeof value !== 'string') return this.allAccounts;
    return this.allAccounts.filter(acc =>
      acc.name.toLowerCase().includes(filterValue) ||
      (acc.code && acc.code.toLowerCase().includes(filterValue)) ||
      (acc.standard_code && acc.standard_code.toLowerCase().includes(filterValue))
    );
  }

  getParentName(acc: Account): string {
    if (!acc.parent_entity_id) return '';
    const parent = this.rawAccounts.find(p => p.entity_id === acc.parent_entity_id);
    return parent ? parent.name : '';
  }

  displayAccount(acc?: Account): string {
    if (!acc) return '';
    const parentName = this.getParentName(acc);
    return parentName ? `${acc.name} (${parentName})` : acc.name;
  }

  onAccountSelected(acc: Account, index: number): void {
    this.lines.at(index).get('account_id')?.setValue(acc.entity_id);
  }

  get lines(): FormArray {
    return this.entryForm.get('lines') as FormArray;
  }

  addLine(side: 'debit' | 'credit'): void {
    this.lines.push(this.createLine(side));
    this.setupFilter(this.lines.length - 1);
  }

  removeLine(index: number): void {
    this.lines.removeAt(index);
    this.filteredAccounts.splice(index, 1);
  }

  get totalDebit(): number {
    return this.lines.controls.filter(c => c.get('side')?.value === 'debit').reduce((sum, c) => sum + (c.get('amount')?.value || 0), 0);
  }

  get totalCredit(): number {
    return this.lines.controls.filter(c => c.get('side')?.value === 'credit').reduce((sum, c) => sum + (c.get('amount')?.value || 0), 0);
  }

  get isBalanced(): boolean {
    return this.totalDebit === this.totalCredit && this.totalDebit > 0;
  }

  removeEvidence(index: number): void {
    this.uploadedEvidences.splice(index, 1);
    this.syncEvidenceIds();
  }

  private syncEvidenceIds(): void {
    this.entryForm.get('evidence_ids')?.setValue(this.uploadedEvidences.map(e => e.entity_id));
  }

  getThumbnailUrl(eid: number): string {
    return this.evidenceService.getThumbnailUrl(eid);
  }

  onDragOver(event: DragEvent): void { event.preventDefault(); event.stopPropagation(); this.isDragging = true; }
  onDragLeave(event: DragEvent): void { event.preventDefault(); event.stopPropagation(); this.isDragging = false; }
  onDrop(event: DragEvent): void {
    event.preventDefault(); event.stopPropagation(); this.isDragging = false;
    if (event.dataTransfer?.files) this.uploadFiles(event.dataTransfer.files);
  }
  onFileSelected(event: any): void {
    if (event.target.files) this.uploadFiles(event.target.files);
  }

  private uploadFiles(files: FileList | File[]): void {
    Array.from(files).forEach(file => {
      this.evidenceService.uploadEvidence(file, file.name).subscribe({
        next: (ev) => { this.uploadedEvidences.push(ev); this.syncEvidenceIds(); },
        error: () => alert('Upload failed: ' + file.name)
      });
    });
  }

  getValue(): DraftEntry {
    const lines = this.lines.controls.map(c => ({
      side: c.get('side')?.value,
      account_id: c.get('account_id')?.value,
      amount: c.get('amount')?.value || 0
    })).filter(l => l.account_id != null);
    return {
      journal_date: this.entryForm.get('date')?.value,
      description: this.entryForm.get('description')?.value || undefined,
      sort_order: this.entryIndex,
      lines,
      evidence_ids: this.uploadedEvidences.map(e => e.entity_id)
    };
  }

  onRemove(): void {
    this.remove.emit();
  }
}
