import { Component, OnInit, inject, Input, OnChanges, SimpleChanges, ViewChild, ElementRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormBuilder, FormGroup, FormArray, Validators, ReactiveFormsModule, FormsModule } from '@angular/forms';
import { MatAutocompleteModule } from '@angular/material/autocomplete';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatIconModule } from '@angular/material/icon';
import { JournalService, Journal } from '../../../core/services/journal/journal.service';
import { AccountService, Account } from '../../../core/services/account/account.service';
import { EvidenceService, Evidence } from '../../../core/services/evidence/evidence.service';
import { FiscalYearService } from '../../../core/services/fiscal-year/fiscal-year.service';
import { Observable, map, startWith } from 'rxjs';

@Component({
  selector: 'app-journal-form',
  standalone: true,
  imports: [CommonModule, ReactiveFormsModule, FormsModule, MatAutocompleteModule, MatFormFieldModule, MatInputModule, MatIconModule],
  templateUrl: './journal-form.component.html',
  styleUrls: ['./journal-form.component.scss']
})
export class JournalFormComponent implements OnInit, OnChanges {
  private fb = inject(FormBuilder);
  private journalService = inject(JournalService);
  private accountService = inject(AccountService);
  private evidenceService = inject(EvidenceService);
  private fiscalYearService = inject(FiscalYearService);

  @Input() editData: Journal | null = null;

  journalForm!: FormGroup;
  allAccounts: Account[] = [];
  rawAccounts: Account[] = []; // Full list for parent lookup
  filteredAccounts: Observable<Account[]>[] = [];
  uploadedEvidences: Evidence[] = [];
  isDragging = false;
  isClosed$ = this.fiscalYearService.isCurrentYearClosed$;
  @ViewChild('dateInput') dateInput!: ElementRef<HTMLInputElement>;

  ngOnInit(): void {
    // Initialize form immediately to avoid undefined errors
    this.initForm();

    this.accountService.getAccounts().subscribe(accs => {
      this.rawAccounts = accs;
      this.allAccounts = accs.filter(a => a.is_abstract !== 1);

      // If editing, reload data once accounts are available to properly show names
      if (this.editData) {
        this.loadEditData(this.editData);
      }
      this.updateAllFilters();
    });

    this.isClosed$.subscribe(closed => {
      if (closed) {
        this.journalForm?.disable();
      } else {
        this.journalForm?.enable();
      }
    });
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['editData'] && this.editData) {
      this.loadEditData(this.editData);
    }
  }

  loadEditData(data: Journal): void {
    this.initForm();
    this.journalForm.patchValue({
      date: data.journal_date,
      description: data.description
    });

    while (this.lines.length) this.lines.removeAt(0);
    this.filteredAccounts = [];

    data.lines.forEach((l, i) => {
      const g = this.createLine(l.side);
      const acc = this.allAccounts.find(a => a.entity_id === l.account_id);
      g.patchValue({
        ...l,
        account_search: acc
      });
      this.lines.push(g);
      this.setupFilter(i);
    });

    // Load existing evidences
    this.uploadedEvidences = [];
    if (data.evidence_ids && data.evidence_ids.length > 0) {
      data.evidence_ids.forEach(id => {
        this.evidenceService.getEvidence(id).subscribe({
          next: (ev) => {
            this.uploadedEvidences.push(ev);
            // Keep form control in sync
            this.journalForm.get('evidence_ids')?.setValue(this.uploadedEvidences.map(e => e.entity_id));
          },
          error: (err) => console.error(`Failed to load evidence ${id}`, err)
        });
      });
    }
  }

  initForm(): void {
    this.journalForm = this.fb.group({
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
      account_id: [null, Validators.required],
      account_search: [''],
      amount: [0, [Validators.required, Validators.min(1)]]
    });
  }

  updateAllFilters(): void {
    this.filteredAccounts = [];
    this.lines.controls.forEach((_, i) => {
      this.setupFilter(i);
    });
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
    if (typeof value !== 'string') return this.allAccounts; // If it's an Account object, show all (or could filter by selected)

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
    return this.journalForm.get('lines') as FormArray;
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
    return this.lines.controls
      .filter(c => c.get('side')?.value === 'debit')
      .reduce((sum, c) => sum + (c.get('amount')?.value || 0), 0);
  }

  get totalCredit(): number {
    return this.lines.controls
      .filter(c => c.get('side')?.value === 'credit')
      .reduce((sum, c) => sum + (c.get('amount')?.value || 0), 0);
  }

  get isBalanced(): boolean {
    return this.totalDebit === this.totalCredit && this.totalDebit > 0;
  }

  removeEvidence(index: number): void {
    this.uploadedEvidences.splice(index, 1);
    this.syncEvidenceIds();
  }

  private syncEvidenceIds(): void {
    const ids = this.uploadedEvidences.map(e => e.entity_id);
    this.journalForm.get('evidence_ids')?.setValue(ids);
  }

  getThumbnailUrl(eid: number): string {
    return this.evidenceService.getThumbnailUrl(eid);
  }

  onDragOver(event: DragEvent): void {
    event.preventDefault();
    event.stopPropagation();
    this.isDragging = true;
  }

  onDragLeave(event: DragEvent): void {
    event.preventDefault();
    event.stopPropagation();
    this.isDragging = false;
  }

  onDrop(event: DragEvent): void {
    event.preventDefault();
    event.stopPropagation();
    this.isDragging = false;

    if (event.dataTransfer?.files) {
      this.uploadFiles(event.dataTransfer.files);
    }
  }

  onFileSelected(event: any): void {
    const files = event.target.files;
    if (files) {
      this.uploadFiles(files);
    }
  }

  private uploadFiles(files: FileList | File[]): void {
    Array.from(files).forEach(file => {
      this.evidenceService.uploadEvidence(file, file.name).subscribe({
        next: (ev) => {
          this.uploadedEvidences.push(ev);
          this.syncEvidenceIds();
        },
        error: (err) => alert('Upload failed: ' + file.name)
      });
    });
  }

  onSubmit(): void {
    if (this.journalForm.valid && this.isBalanced) {
      const payload = {
        ...this.journalForm.value,
        evidence_ids: this.uploadedEvidences.map(e => e.entity_id)
      };

      if (this.editData) {
        this.journalService.updateJournal(this.editData.entity_id, {
          ...payload,
          expected_revision: this.editData.revision
        }).subscribe({
          next: () => {
            alert('更新しました');
            this.clearEdit();
          },
          error: (err) => alert('Error: ' + err.error.detail)
        });
      } else {
        this.journalService.createJournal(payload).subscribe({
          next: (res) => {
            this.initForm();
          },
          error: (err) => alert('Error: ' + err.error.detail)
        });
      }
    }
  }

  clearEdit(): void {
    this.editData = null;
    this.initForm();
    this.updateAllFilters();
  }

  focusForm(): void {
    setTimeout(() => {
      this.dateInput?.nativeElement?.focus();
    }, 100);
  }
}
