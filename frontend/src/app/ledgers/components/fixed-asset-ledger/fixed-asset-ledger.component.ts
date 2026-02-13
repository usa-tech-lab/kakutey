import { Component, OnInit, inject, signal, computed } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule, ReactiveFormsModule, FormBuilder, FormGroup, Validators } from '@angular/forms';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatIconModule } from '@angular/material/icon';
import { FixedAssetService, FixedAsset, DepreciationCandidate } from '../../../core/services/fixed-asset/fixed-asset.service';
import { FiscalYearService } from '../../../core/services/fiscal-year/fiscal-year.service';
import { NotificationService } from '../../../core/services/notification/notification.service';

@Component({
  selector: 'app-fixed-asset-ledger',
  standalone: true,
  imports: [CommonModule, FormsModule, ReactiveFormsModule, MatFormFieldModule, MatInputModule, MatIconModule],
  templateUrl: './fixed-asset-ledger.component.html',
  styleUrls: ['./fixed-asset-ledger.component.scss']
})
export class FixedAssetLedgerComponent implements OnInit {
  private fb = inject(FormBuilder);
  private fixedAssetService = inject(FixedAssetService);
  private fiscalYearService = inject(FiscalYearService);
  private notificationService = inject(NotificationService);

  private allAssets = signal<(FixedAsset & { dep?: any })[]>([]);
  searchTerm = signal<string>('');

  filteredAssets = computed(() => {
    const term = this.searchTerm().toLowerCase();
    const assets = this.allAssets();
    if (!term) return assets;

    return assets.filter(a =>
      a.name.toLowerCase().includes(term) ||
      a.acquisition_date.toString().includes(term) ||
      a.acquisition_cost.toString().includes(term)
    );
  });

  candidates: any[] = [];
  assetForm!: FormGroup;
  isClosed$ = this.fiscalYearService.isCurrentYearClosed$;

  // Depreciation link UI state
  depCandidatesForAsset: { [eid: number]: DepreciationCandidate[] } = {};
  showDepCandidates: number | null = null;

  ngOnInit(): void {
    this.initForm();
    this.fiscalYearService.currentYear$.subscribe(() => {
      this.loadAssets();
      this.loadCandidates();
    });
    this.notificationService.on('fixed_asset_updated').subscribe(() => {
      this.loadAssets();
      this.loadCandidates();
    });
    this.notificationService.on('journal_updated').subscribe(() => {
      this.loadCandidates();
    });
    this.notificationService.on('closing_updated').subscribe(() => {
      this.fiscalYearService.loadFiscalYearInfo().subscribe(() => {
        this.loadAssets();
      });
    });
    this.isClosed$.subscribe(closed => {
      if (closed) {
        this.assetForm.disable();
      } else {
        this.assetForm.enable();
      }
    });
  }

  loadCandidates(): void {
    this.fixedAssetService.getCandidates().subscribe(res => {
      this.candidates = res;
    });
  }

  initForm(): void {
    this.assetForm = this.fb.group({
      name: ['', Validators.required],
      acquisition_date: [new Date().toISOString().substring(0, 10), Validators.required],
      acquisition_cost: [null, [Validators.required, Validators.min(1)]],
      useful_life: [null, [Validators.required, Validators.min(1)]],
      depreciation_method: ['straight_line', Validators.required],
      purchase_journal_entity_id: [null]
    });
  }

  onCandidateSelect(event: Event): void {
    const value = (event.target as HTMLSelectElement).value;
    if (!value) {
      this.assetForm.patchValue({ purchase_journal_entity_id: null });
      return;
    }
    const c = this.candidates.find(c => c.journal_entity_id === +value);
    if (c) {
      this.assetForm.patchValue({
        name: c.description || c.account_name,
        acquisition_date: c.date,
        acquisition_cost: c.amount,
        purchase_journal_entity_id: c.journal_entity_id
      });
    }
  }

  loadAssets(): void {
    const year = this.fiscalYearService.getCurrentYear();
    const fyInfo = this.fiscalYearService.getFiscalYearInfo();
    const currentFy = fyInfo?.available_years.find(fy => fy.year === year);

    this.fixedAssetService.getFixedAssets().subscribe(assets => {
      const assetsWithDep = assets as (FixedAsset & { dep?: any })[];

      assetsWithDep.forEach(a => {
        const journals = a.depreciation_journals || [];
        const accumulated = journals.reduce((s, j) => s + j.amount, 0);
        const expense = currentFy
          ? journals.filter(j => j.date >= currentFy.start_date && j.date <= currentFy.end_date)
                    .reduce((s, j) => s + j.amount, 0)
          : 0;
        a.dep = {
          depreciation_expense: expense,
          accumulated_depreciation: accumulated,
          book_value: a.acquisition_cost - accumulated
        };
      });

      this.allAssets.set(assetsWithDep);
    });
  }

  onSubmit(): void {
    if (this.assetForm.valid) {
      this.fixedAssetService.createFixedAsset(this.assetForm.value).subscribe({
        next: () => {
          alert('登録しました');
          this.assetForm.reset({
            acquisition_date: new Date().toISOString().substring(0, 10),
            depreciation_method: 'straight_line'
          });
          this.loadAssets();
          this.loadCandidates();
        },
        error: (err: any) => alert('Error: ' + (err.error?.detail || err.message))
      });
    }
  }

  deleteAsset(eid: number): void {
    if (confirm('この固定資産を削除しますか？')) {
      this.fixedAssetService.deleteFixedAsset(eid).subscribe({
        next: () => {
          alert('削除しました');
          this.loadAssets();
          this.loadCandidates();
        },
        error: (err: any) => alert('削除できません: ' + (err.error?.detail || err.message))
      });
    }
  }

  isJournalInClosedFy(journalDate: string): boolean {
    const fyInfo = this.fiscalYearService.getFiscalYearInfo();
    if (!fyInfo) return false;
    return fyInfo.available_years.some(fy =>
      fy.status === 'closed' && journalDate >= fy.start_date && journalDate <= fy.end_date
    );
  }

  // Depreciation journal linking
  toggleDepCandidates(eid: number): void {
    if (this.showDepCandidates === eid) {
      this.showDepCandidates = null;
      return;
    }
    this.showDepCandidates = eid;
    this.fixedAssetService.getDepreciationCandidates(eid).subscribe(cands => {
      this.depCandidatesForAsset[eid] = cands;
    });
  }

  linkDepreciation(assetEid: number, journalEid: number): void {
    this.fixedAssetService.linkDepreciationJournal(assetEid, journalEid).subscribe({
      next: () => {
        this.loadAssets();
        this.toggleDepCandidates(assetEid); // refresh candidates
        this.fixedAssetService.getDepreciationCandidates(assetEid).subscribe(cands => {
          this.depCandidatesForAsset[assetEid] = cands;
        });
      },
      error: (err: any) => alert('リンクできません: ' + (err.error?.detail || err.message))
    });
  }

  unlinkDepreciation(assetEid: number, journalEid: number): void {
    if (confirm('この償却仕訳のリンクを解除しますか？')) {
      this.fixedAssetService.unlinkDepreciationJournal(assetEid, journalEid).subscribe({
        next: () => this.loadAssets(),
        error: (err: any) => alert('解除できません: ' + (err.error?.detail || err.message))
      });
    }
  }
}
