import { AsyncPipe } from '@angular/common';
import { Component, inject } from '@angular/core';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from './auth.service';
import { UserRole } from './auth.types';

@Component({
  selector: 'cr-app-shell',
  imports: [AsyncPipe, RouterLink, RouterLinkActive, RouterOutlet],
  templateUrl: './app-shell.component.html',
  styleUrl: './app-shell.component.scss',
})
export class AppShellComponent {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);

  readonly user$ = this.auth.user$;
  logoutError = '';
  navigationOpen = false;

  canManageUsers(role: UserRole): boolean {
    return role === 'super_admin';
  }

  canViewAdminTools(role: UserRole): boolean {
    return role === 'super_admin' || role === 'admin';
  }

  canViewAcademics(role: UserRole): boolean {
    return role === 'super_admin' || role === 'admin' || role === 'accountant' || role === 'teacher';
  }

  hasPersonalProfile(role: UserRole): boolean {
    return role === 'student' || role === 'teacher';
  }

  canAccessFinance(role: UserRole): boolean {
    return role === 'super_admin' || role === 'admin' || role === 'accountant';
  }

  isStudent(role: UserRole): boolean {
    return role === 'student';
  }

  canManageAttendance(role: UserRole): boolean {
    return role === 'super_admin' || role === 'admin' || role === 'teacher';
  }

  roleLabel(role: UserRole): string {
    return role.replace('_', ' ');
  }

  closeNavigation(): void {
    this.navigationOpen = false;
  }

  logout(): void {
    this.logoutError = '';
    this.auth.logout().subscribe({
      next: () => void this.router.navigateByUrl('/login'),
      error: () => {
        this.logoutError = 'Unable to revoke this session. Check your connection and try again.';
      },
    });
  }
}
