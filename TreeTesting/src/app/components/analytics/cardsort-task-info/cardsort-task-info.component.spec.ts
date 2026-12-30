import { NO_ERRORS_SCHEMA } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { CommonModule } from '@angular/common';
import { CardSortTaskInfo } from 'src/app/models/task-info';
import { CardsortTaskInfoComponent } from './cardsort-task-info.component';

describe('Card sort report states', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [CommonModule],
      declarations: [CardsortTaskInfoComponent],
      // Only the parent decides which chart components to mount.
      schemas: [NO_ERRORS_SCHEMA]
    }).compileComponents();
  });

  function render(distribution: number[][], icoord: number[][]): HTMLElement {
    const fixture = TestBed.createComponent(CardsortTaskInfoComponent);
    fixture.componentInstance.taskInfo = {
      distribution, dendrogramData: {icoord}
    } as CardSortTaskInfo;
    fixture.detectChanges();
    return fixture.nativeElement;
  }

  it('shows an empty state for no placements', () => {
    for (const matrix of [[], [[0, 0]]]) {
      const view = render(matrix, []);
      expect(view.textContent).toContain('Нет данных');
      expect(view.querySelector('app-heatmap, app-dendrogram')).toBeNull();
    }
  });

  it('keeps counts for one card without mounting an empty dendrogram', () => {
    const view = render([[1]], []);
    expect(view.querySelector('app-heatmap')).not.toBeNull();
    expect(view.querySelector('app-dendrogram')).toBeNull();
    expect(view.textContent).toContain('две карточки');
  });

  it('mounts the dendrogram for populated coordinates', () => {
    const view = render([[2, 1]], [[5, 5, 15, 15]]);
    expect(view.querySelector('app-dendrogram')).not.toBeNull();
    expect(view.querySelector('app-match-table')).not.toBeNull();
  });
});
