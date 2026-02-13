import { Component, Input } from '@angular/core';
import { CommonModule } from '@angular/common';
import { PlData } from '../../core/services/financial-statement/financial-statement.service';

@Component({
  selector: 'app-pl-table',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './pl-table.component.html',
  styleUrl: './pl-table.component.scss'
})
export class PlTableComponent {
  @Input({ required: true }) data!: PlData;

  getCurrency(amount: number): string {
    if (amount < 0) {
      return '△' + new Intl.NumberFormat('ja-JP', { style: 'currency', currency: 'JPY' }).format(Math.abs(amount));
    }
    return new Intl.NumberFormat('ja-JP', { style: 'currency', currency: 'JPY' }).format(amount);
  }
}