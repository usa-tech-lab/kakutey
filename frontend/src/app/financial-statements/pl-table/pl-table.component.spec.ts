import { ComponentFixture, TestBed } from '@angular/core/testing';

import { PlTableComponent } from './pl-table.component';

describe('PlTableComponent', () => {
  let component: PlTableComponent;
  let fixture: ComponentFixture<PlTableComponent>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [PlTableComponent]
    })
    .compileComponents();

    fixture = TestBed.createComponent(PlTableComponent);
    component = fixture.componentInstance;
    component.data = {
      year: 2024,
      sections: [],
      net_income: 0
    };
    fixture.detectChanges();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
