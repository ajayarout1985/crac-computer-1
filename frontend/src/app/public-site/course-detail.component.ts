import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { TitleCasePipe } from '@angular/common';
import { CoursePublic, PublicApiService } from './public-api.service';
import { PageMetaService } from './page-meta.service';

@Component({
  selector: 'cr-course-detail',
  imports: [RouterLink, TitleCasePipe],
  templateUrl: './course-detail.component.html',
})
export class CourseDetailComponent implements OnInit {
  private readonly api = inject(PublicApiService);
  private readonly route = inject(ActivatedRoute);
  private readonly pageMeta = inject(PageMetaService);
  private readonly changeDetector = inject(ChangeDetectorRef);

  course: CoursePublic | null = null;
  loading = true;
  notFound = false;
  unavailable = false;

  ngOnInit(): void {
    const slug = this.route.snapshot.paramMap.get('slug');
    if (!slug) {
      this.loading = false;
      this.notFound = true;
      return;
    }

    this.api.getCourse(slug).subscribe({
      next: (course) => {
        this.course = course;
        this.loading = false;
        this.pageMeta.update(course.title, course.short_description);
        this.changeDetector.markForCheck();
      },
      error: (error: { status?: number }) => {
        this.loading = false;
        this.notFound = error.status === 404;
        this.unavailable = !this.notFound;
        this.pageMeta.update('Course details', 'Course details published by CRAC COMPUTER.');
        this.changeDetector.markForCheck();
      },
    });
  }
}
