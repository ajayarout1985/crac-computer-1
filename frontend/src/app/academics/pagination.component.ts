import { Component, EventEmitter, Input, Output } from '@angular/core';

@Component({
  selector: 'cr-pagination',
  template: `
    @if (total > 0) {
      <div class="pagination" role="navigation" aria-label="Pagination">
        <span class="summary">
          Showing {{ startItem }}–{{ endItem }} of {{ total }}
        </span>
        <div class="controls">
          <button
            type="button"
            class="btn btn-sm"
            [disabled]="page <= 1"
            (click)="go(page - 1)"
          >
            Previous
          </button>
          <span class="page-label">Page {{ page }} of {{ totalPages }}</span>
          <button
            type="button"
            class="btn btn-sm"
            [disabled]="page >= totalPages"
            (click)="go(page + 1)"
          >
            Next
          </button>
        </div>
      </div>
    }
  `,
  styles: `
    .pagination {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 0.75rem;
      margin-top: 1rem;
      color: #4b5c74;
      font-size: 0.85rem;
    }
    .controls {
      display: flex;
      align-items: center;
      gap: 0.5rem;
    }
    .btn {
      min-height: 2rem;
      padding: 0.25rem 0.7rem;
      border: 1px solid #cbd6e3;
      border-radius: 0.4rem;
      color: #1f334d;
      background: #fff;
      font-weight: 650;
      cursor: pointer;
    }
    .btn:disabled {
      opacity: 0.5;
      cursor: not-allowed;
    }
  `,
})
export class PaginationComponent {
  @Input() page = 1;
  @Input() pageSize = 10;
  @Input() total = 0;
  @Input() totalPages = 1;
  @Output() pageChange = new EventEmitter<number>();

  get startItem(): number {
    return (this.page - 1) * this.pageSize + 1;
  }

  get endItem(): number {
    return Math.min(this.total, this.page * this.pageSize);
  }

  go(target: number): void {
    if (target >= 1 && target <= this.totalPages && target !== this.page) {
      this.pageChange.emit(target);
    }
  }
}
