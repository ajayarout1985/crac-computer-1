import { Routes } from '@angular/router';
import { authGuard, roleGuard } from './auth/auth.guards';
import { AppShellComponent } from './auth/app-shell.component';
import { AuditLogComponent } from './auth/audit-log.component';
import { DashboardComponent } from './auth/dashboard.component';
import { ForbiddenComponent } from './auth/forbidden.component';
import { InstituteSettingsComponent } from './auth/institute-settings.component';
import { LoginComponent } from './auth/login.component';
import { UserManagementComponent } from './auth/user-management.component';
import { AboutComponent } from './public-site/about.component';
import { AdmissionsComponent } from './public-site/admissions.component';
import { CertificateVerificationComponent } from './public-site/certificate-verification.component';
import { ContactComponent } from './public-site/contact.component';
import { CourseDetailComponent } from './public-site/course-detail.component';
import { CoursesComponent } from './public-site/courses.component';
import { HomeComponent } from './public-site/home.component';
import { InternshipsComponent } from './public-site/internships.component';
import { PrivacyComponent } from './public-site/privacy.component';
import { PublicShellComponent } from './public-site/public-shell.component';
import { TermsComponent } from './public-site/terms.component';

export const routes: Routes = [
  {
    path: '',
    component: PublicShellComponent,
    children: [
      { path: '', pathMatch: 'full', component: HomeComponent },
      { path: 'about', component: AboutComponent },
      { path: 'courses/:slug', component: CourseDetailComponent },
      { path: 'courses', component: CoursesComponent },
      { path: 'internships', component: InternshipsComponent },
      { path: 'admissions', component: AdmissionsComponent },
      { path: 'contact', component: ContactComponent },
      { path: 'login', component: LoginComponent },
      { path: 'verify-certificate', component: CertificateVerificationComponent },
      { path: 'privacy', component: PrivacyComponent },
      { path: 'terms', component: TermsComponent },
    ],
  },
  { path: 'forbidden', component: ForbiddenComponent },
  {
    path: 'app',
    component: AppShellComponent,
    canActivate: [authGuard],
    children: [
      { path: '', component: DashboardComponent },
      {
        path: 'courses',
        loadComponent: () =>
          import('./academics/courses.component').then((m) => m.CoursesManageComponent),
        canActivate: [roleGuard],
        data: { roles: ['super_admin', 'admin', 'accountant', 'teacher'] },
      },
      {
        path: 'batches',
        loadComponent: () =>
          import('./academics/batches.component').then((m) => m.BatchesManageComponent),
        canActivate: [roleGuard],
        data: { roles: ['super_admin', 'admin', 'accountant', 'teacher'] },
      },
      {
        path: 'students',
        loadComponent: () =>
          import('./academics/students.component').then((m) => m.StudentsManageComponent),
        canActivate: [roleGuard],
        data: { roles: ['super_admin', 'admin', 'accountant', 'teacher'] },
      },
      {
        path: 'students/:id',
        loadComponent: () =>
          import('./academics/student-profile.component').then((m) => m.StudentProfileComponent),
        canActivate: [roleGuard],
        data: { roles: ['super_admin', 'admin', 'accountant', 'teacher'] },
      },
      {
        path: 'teachers',
        loadComponent: () =>
          import('./academics/teachers.component').then((m) => m.TeachersManageComponent),
        canActivate: [roleGuard],
        data: { roles: ['super_admin', 'admin'] },
      },
      {
        path: 'staff',
        loadComponent: () =>
          import('./academics/staff.component').then((m) => m.StaffManageComponent),
        canActivate: [roleGuard],
        data: { roles: ['super_admin', 'admin'] },
      },
      {
        path: 'my-profile',
        loadComponent: () =>
          import('./academics/my-profile.component').then((m) => m.MyProfileComponent),
        canActivate: [roleGuard],
        data: { roles: ['student', 'teacher'] },
      },
      {
        path: 'my-fees',
        loadComponent: () =>
          import('./finance/my-fees.component').then((m) => m.MyFeesComponent),
        canActivate: [roleGuard],
        data: { roles: ['student'] },
      },
      {
        path: 'my-attendance',
        loadComponent: () =>
          import('./attendance/my-attendance.component').then((m) => m.MyAttendanceComponent),
        canActivate: [roleGuard],
        data: { roles: ['student'] },
      },
      {
        path: 'my-certificates',
        loadComponent: () =>
          import('./certificates/my-certificates.component').then(
            (m) => m.MyCertificatesComponent,
          ),
        canActivate: [roleGuard],
        data: { roles: ['student'] },
      },
      {
        path: 'certificates',
        loadComponent: () =>
          import('./certificates/certificates-manage.component').then(
            (m) => m.CertificatesManageComponent,
          ),
        canActivate: [roleGuard],
        data: { roles: ['super_admin', 'admin'] },
      },
      {
        path: 'attendance',
        loadComponent: () =>
          import('./attendance/attendance-manage.component').then(
            (m) => m.AttendanceManageComponent,
          ),
        canActivate: [roleGuard],
        data: { roles: ['super_admin', 'admin', 'teacher'] },
      },
      {
        path: 'fees',
        loadComponent: () =>
          import('./finance/fees-manage.component').then((m) => m.FeesManageComponent),
        canActivate: [roleGuard],
        data: { roles: ['super_admin', 'admin', 'accountant'] },
      },
      {
        path: 'reports',
        loadComponent: () =>
          import('./reports/reports.component').then((m) => m.ReportsComponent),
        canActivate: [roleGuard],
        data: { roles: ['super_admin', 'admin', 'accountant'] },
      },
      {
        path: 'settings',
        component: InstituteSettingsComponent,
        canActivate: [roleGuard],
        data: { roles: ['super_admin', 'admin'] },
      },
      {
        path: 'audit',
        component: AuditLogComponent,
        canActivate: [roleGuard],
        data: { roles: ['super_admin', 'admin'] },
      },
      {
        path: 'users',
        component: UserManagementComponent,
        canActivate: [roleGuard],
        data: { roles: ['super_admin'] },
      },
    ],
  },
  { path: '**', redirectTo: '' },
];
