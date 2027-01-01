import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { InstitutePublic, PublicApiService } from './public-api.service';

@Component({
  selector: 'cr-public-shell',
  imports: [RouterLink, RouterLinkActive, RouterOutlet],
  templateUrl: './public-shell.component.html',
  styleUrl: './public-shell.component.scss',
})
export class PublicShellComponent implements OnInit {
  private readonly api = inject(PublicApiService);
  private readonly changeDetector = inject(ChangeDetectorRef);

  readonly currentYear = new Date().getFullYear();
  institute: InstitutePublic | null = null;
  instituteUnavailable = false;
  menuOpen = false;

  ngOnInit(): void {
    this.api.getInstitute().subscribe({
      next: (institute) => {
        this.institute = institute;
        this.changeDetector.markForCheck();
      },
      error: () => {
        this.instituteUnavailable = true;
        this.changeDetector.markForCheck();
      },
    });
  }

  closeMenu(): void {
    this.menuOpen = false;
  }
}
