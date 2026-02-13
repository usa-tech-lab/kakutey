import { Component, Input, OnChanges } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatIconModule } from '@angular/material/icon';
import { BsData, BsSection } from '../../core/services/financial-statement/financial-statement.service';

@Component({
  selector: 'app-bs-table',
  standalone: true,
  imports: [CommonModule, MatIconModule],
  templateUrl: './bs-table.component.html',
  styleUrl: './bs-table.component.scss'
})
export class BsTableComponent implements OnChanges {
  @Input({ required: true }) data!: BsData;

  assetSections: BsSection[] = [];
  liabilitySections: BsSection[] = [];
  equitySections: BsSection[] = [];

  ngOnChanges(): void {
    if (this.data) {
      this.assetSections = this.data.sections.filter(s => s.category === '資産の部');
      this.liabilitySections = this.data.sections.filter(s => s.category === '負債の部');
      this.equitySections = this.data.sections.filter(s =>
        s.category === '純資産の部' || s.category === '負債純資産の部'
      );
    }
  }

  getCurrency(amount: number): string {
    if (amount < 0) {
      return '△' + new Intl.NumberFormat('ja-JP', { style: 'currency', currency: 'JPY' }).format(Math.abs(amount));
    }
    return new Intl.NumberFormat('ja-JP', { style: 'currency', currency: 'JPY' }).format(amount);
  }
}
