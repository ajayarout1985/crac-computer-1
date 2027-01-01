import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { TitleCasePipe } from '@angular/common';
import { CoursePublic, PublicApiService } from './public-api.service';
import { PageMetaService } from './page-meta.service';

@Component({
  selector: 'cr-courses',
  imports: [RouterLink, TitleCasePipe],
  templateUrl: './courses.component.html',
})
export class CoursesComponent implements OnInit {
  private readonly api = inject(PublicApiService);
  private readonly pageMeta = inject(PageMetaService);
  private readonly changeDetector = inject(ChangeDetectorRef);

  courses: CoursePublic[] = [];
  loading = true;
  unavailable = false;

  ngOnInit(): void {
    this.pageMeta.update(
      'Courses',
      'Browse course details published by CRAC COMPUTER in Agarapada, Bhadrak.',
    );
    this.api.getCourses().subscribe({
      next: (courses) => {
        this.courses = courses;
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
