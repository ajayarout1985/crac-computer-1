import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { CoursePublic, PublicApiService } from './public-api.service';
import { PageMetaService } from './page-meta.service';

@Component({
  selector: 'cr-internships',
  imports: [RouterLink],
  templateUrl: './internships.component.html',
})
export class InternshipsComponent implements OnInit {
  private readonly api = inject(PublicApiService);
  private readonly pageMeta = inject(PageMetaService);
  private readonly changeDetector = inject(ChangeDetectorRef);

  courses: CoursePublic[] = [];
  loading = true;
  unavailable = false;

  ngOnInit(): void {
    this.pageMeta.update(
      'Internship and practical training',
      'Review practical training information published by CRAC COMPUTER.',
    );
    this.api.getCourses().subscribe({
      next: (courses) => {
        this.courses = courses.filter((course) => course.internship_available);
        this.loading = false;
        this.changeDetector.markForCheck();
      },
      error: () => {
        this.unavailable = true;
        this.loading = false;
        this.changeDetector.markForCheck();
      },
    });
  }
}
