import { ChangeDetectorRef, Component, inject, OnInit } from '@angular/core';
import {
  FormBuilder,
  FormsModule,
  ReactiveFormsModule,
  Validators,
} from '@angular/forms';
import { AuthService } from './auth.service';
import { AuthUser, UserRole } from './auth.types';

@Component({
  selector: 'cr-user-management',
  imports: [FormsModule, ReactiveFormsModule],
  template: `
    <section class="page">
      <header class="page-head">
        <div>
          <p class="eyebrow">ACCESS CONTROL</p>
          <h1>User accounts</h1>
          <p class="sub">Create, update, activate/deactivate, and remove staff or student accounts.</p>
        </div>
        <button type="button" class="btn-primary" (click)="openCreate()">
          + Add User
        </button>
      </header>

      @if (feedbackMessage) {
        <p class="banner ok" role="status">{{ feedbackMessage }}</p>
      }
      @if (errorMessage) {
        <p class="banner err" role="alert">{{ errorMessage }}</p>
      }

      @if (showForm) {
        <form class="form-card entry-modal" role="dialog" aria-modal="true" aria-labelledby="user-form-title" [formGroup]="userForm" (ngSubmit)="submitForm()">
          <div class="form-head">
            <h2 id="user-form-title">{{ editingUser ? 'Edit user account' : 'Create new user' }}</h2>
            <button type="button" class="btn-ghost" (click)="closeForm()">Cancel</button>
          </div>

          <div class="form-grid">
            <label>
              <span>Email *</span>
              <input type="email" formControlName="email" placeholder="user@crac.edu" />
              @if (userForm.controls.email.touched && userForm.controls.email.invalid) {
                <small class="field-err">Enter a valid email address.</small>
              }
            </label>

            <label>
              <span>Role *</span>
              <select formControlName="role">
                @if (editingUser?.role === 'super_admin') {
                  <option value="super_admin">Super Admin</option>
                }
                <option value="admin">Admin</option>
                <option value="accountant">Accountant</option>
                <option value="teacher">Teacher</option>
                <option value="student">Student</option>
              </select>
            </label>

            <label>
              <span>{{ editingUser ? 'New password (optional)' : 'Password *' }}</span>
              <input
                type="password"
                formControlName="password"
                [placeholder]="editingUser ? 'Leave blank to keep current password' : 'Minimum 12 characters'"
              />
              @if (userForm.controls.password.touched && userForm.controls.password.invalid) {
                <small class="field-err">Password must be at least 12 characters.</small>
              }
            </label>

            @if (editingUser) {
              <label class="checkbox-wrap">
                <input type="checkbox" formControlName="is_active" />
                <span>Account active</span>
              </label>
            }
          </div>

          @if (formError) {
            <p class="banner err" role="alert">{{ formError }}</p>
          }

          <div class="form-actions">
            <button type="submit" class="btn-primary" [disabled]="saving">
              {{ saving ? 'Saving…' : editingUser ? 'Save changes' : 'Create user' }}
            </button>
            <button type="button" class="btn-ghost" (click)="closeForm()">Cancel</button>
          </div>
        </form>
      }

      <div class="toolbar">
        <input
          type="search"
          aria-label="Search accounts by email"
          placeholder="Search by email…"
          [(ngModel)]="searchTerm"
        />
        <select aria-label="Filter by role" [(ngModel)]="roleFilter">
          <option value="">All roles</option>
          <option value="super_admin">Super Admin</option>
          <option value="admin">Admin</option>
          <option value="accountant">Accountant</option>
          <option value="teacher">Teacher</option>
          <option value="student">Student</option>
        </select>
        <select aria-label="Filter by status" [(ngModel)]="statusFilter">
          <option value="">All statuses</option>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
        </select>
      </div>

      @if (loading) {
        <p role="status">Loading accounts…</p>
      } @else if (filteredUsers.length === 0) {
        <div class="empty-box">
          <p><strong>No data found.</strong> No accounts match your filters.</p>
        </div>
      } @else {
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Email</th>
                <th>Role</th>
                <th>Status</th>
                <th class="actions-col">Actions</th>
              </tr>
            </thead>
            <tbody>
              @for (user of filteredUsers; track user.id) {
                <tr>
                  <td>
                    <strong>{{ user.email }}</strong>
                    @if (isSelf(user)) {
                      <span class="self-tag">You</span>
                    }
                  </td>
                  <td>
                    <span class="role-badge" [class]="'role-' + user.role">
                      {{ formatRole(user.role) }}
                    </span>
                  </td>
                  <td>
                    <span class="status-badge" [class.active]="user.is_active">
                      {{ user.is_active ? 'Active' : 'Inactive' }}
                    </span>
                  </td>
                  <td class="actions-cell">
                    @if (canEdit(user)) {
                      <button type="button" class="btn-sm" (click)="openEdit(user)">
                        Edit
                      </button>
                    }
                    @if (!isSelf(user) && user.role !== 'super_admin') {
                      <button
                        type="button"
                        class="btn-sm"
                        (click)="toggleActive(user)"
                        [disabled]="busyId === user.id"
                      >
                        {{ user.is_active ? 'Deactivate' : 'Activate' }}
                      </button>
                      @if (confirmDeleteId === user.id) {
                        <button
                          type="button"
                          class="btn-sm danger"
                          (click)="confirmDelete(user)"
                          [disabled]="busyId === user.id"
                        >
                          Confirm delete
                        </button>
                        <button type="button" class="btn-sm" (click)="confirmDeleteId = null">
                          Keep
                        </button>
                      } @else {
                        <button
                          type="button"
                          class="btn-sm danger-outline"
                          (click)="confirmDeleteId = user.id"
                        >
                          Delete
                        </button>
                      }
                    }
                  </td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      }
    </section>
  `,
  styles: `
    .page { display: grid; gap: 1rem; max-width: 82rem; margin: 0 auto; }
    .page-head { display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem; flex-wrap: wrap; }
    .eyebrow { color: var(--cr-royal, #1456d9); font-size: 0.78rem; font-weight: 800; letter-spacing: 0.1em; margin: 0; }
    h1 { margin: 0.2rem 0; color: var(--cr-navy-dark, #071e46); font-size: 1.7rem; font-weight: 800; }
    h2 { margin: 0; font-size: 1.1rem; color: var(--cr-navy-dark, #071e46); }
    .sub { margin: 0; color: var(--cr-muted, #5a6c87); font-size: 0.92rem; }
    .btn-primary { background: var(--cr-royal, #1456d9); color: #fff; border: none; border-radius: 0.55rem; padding: 0.6rem 1.1rem; font-weight: 700; cursor: pointer; }
    .btn-primary:disabled { opacity: 0.65; cursor: not-allowed; }
    .btn-ghost { background: #fff; color: var(--cr-text, #0f2547); border: 1px solid var(--cr-border-strong, #c8d6ea); border-radius: 0.55rem; padding: 0.55rem 0.95rem; font-weight: 600; cursor: pointer; }
    .banner { padding: 0.75rem 1rem; border-radius: 0.6rem; font-size: 0.88rem; font-weight: 600; margin: 0; }
    .banner.ok { background: #e6f8ec; color: #146c38; border: 1px solid #b9ebc9; }
    .banner.err { background: #fef1f0; color: #b91c1c; border: 1px solid #f7c5c2; }
    .form-card { background: #fff; border: 1px solid var(--cr-border, #e0e9f5); border-radius: 0.85rem; padding: 1.25rem; display: grid; gap: 1rem; box-shadow: 0 4px 16px rgb(7 30 70 / 6%); }
    .form-head { display: flex; justify-content: space-between; align-items: center; }
    .form-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr)); gap: 0.9rem; align-items: start; }
    label { display: grid; gap: 0.35rem; font-size: 0.84rem; font-weight: 600; color: var(--cr-navy, #0b2a5b); }
    input, select { padding: 0.55rem 0.75rem; border: 1px solid var(--cr-border-strong, #c8d6ea); border-radius: 0.5rem; font-size: 0.9rem; background: #fff; }
    .checkbox-wrap { display: flex; align-items: center; gap: 0.5rem; padding-top: 1.6rem; }
    .checkbox-wrap input { width: 1rem; height: 1rem; padding: 0; }
    .field-err { color: #b91c1c; font-size: 0.76rem; font-weight: 600; }
    .form-actions { display: flex; gap: 0.65rem; }
    .toolbar { display: flex; gap: 0.75rem; flex-wrap: wrap; }
    .toolbar input { flex: 1; min-width: 14rem; }
    .table-wrap { overflow-x: auto; border: 1px solid var(--cr-border, #e0e9f5); border-radius: 0.85rem; background: #fff; }
    table { width: 100%; border-collapse: collapse; }
    th, td { padding: 0.8rem 1rem; border-bottom: 1px solid #e8eef6; text-align: left; font-size: 0.9rem; }
    th { color: var(--cr-navy, #0b2a5b); background: #edf3fc; font-size: 0.75rem; font-weight: 800; text-transform: uppercase; letter-spacing: 0.05em; }
    .actions-col { width: 18rem; }
    .actions-cell { display: flex; gap: 0.45rem; flex-wrap: wrap; }
    .btn-sm { padding: 0.35rem 0.65rem; border-radius: 0.45rem; border: 1px solid #cbd5e1; background: #fff; font-size: 0.78rem; font-weight: 700; cursor: pointer; color: #0f2547; }
    .btn-sm.danger { background: #dc2626; color: #fff; border-color: #dc2626; }
    .btn-sm.danger-outline { color: #b91c1c; border-color: #fca5a5; }
    .role-badge, .status-badge { display: inline-block; padding: 0.2rem 0.55rem; border-radius: 999px; font-size: 0.74rem; font-weight: 700; text-transform: capitalize; }
    .role-super_admin { background: #f3e8ff; color: #6d28d9; }
    .role-admin { background: #dbeafe; color: #1d4ed8; }
    .role-accountant { background: #fef3c7; color: #b45309; }
    .role-teacher { background: #e0f2fe; color: #0369a1; }
    .role-student { background: #dcfce7; color: #15803d; }
    .status-badge { background: #fee2e2; color: #b91c1c; }
    .status-badge.active { background: #dcfce7; color: #15803d; }
    .self-tag { margin-left: 0.45rem; padding: 0.1rem 0.4rem; border-radius: 0.35rem; background: #ffd21f; color: #071e46; font-size: 0.7rem; font-weight: 800; }
    .empty-box { padding: 1.5rem; border: 1px dashed #cbd5e1; border-radius: 0.85rem; background: #fff; text-align: center; color: #5a6c87; }
  `,
})
export class UserManagementComponent implements OnInit {
  private readonly auth = inject(AuthService);
  private readonly fb = inject(FormBuilder);
  private readonly cdr = inject(ChangeDetectorRef);

  users: AuthUser[] = [];
  loading = true;
  saving = false;
  errorMessage = '';
  feedbackMessage = '';
  formError = '';

  showForm = false;
  editingUser: AuthUser | null = null;
  busyId: string | null = null;
  confirmDeleteId: string | null = null;

  searchTerm = '';
  roleFilter = '';
  statusFilter = '';

  readonly userForm = this.fb.nonNullable.group({
    email: ['', [Validators.required, Validators.email]],
    role: ['teacher' as UserRole, [Validators.required]],
    password: ['', [Validators.required, Validators.minLength(12)]],
    is_active: [true],
  });

  get filteredUsers(): AuthUser[] {
    const q = this.searchTerm.trim().toLowerCase();
    return this.users.filter((u) => {
      if (q && !u.email.toLowerCase().includes(q)) {
        return false;
      }
      if (this.roleFilter && u.role !== this.roleFilter) {
        return false;
      }
      if (this.statusFilter === 'active' && !u.is_active) {
        return false;
      }
      if (this.statusFilter === 'inactive' && u.is_active) {
        return false;
      }
      return true;
    });
  }

  ngOnInit(): void {
    this.loadUsers();
  }

  loadUsers(): void {
    this.loading = true;
    this.errorMessage = '';
    this.auth.listUsers().subscribe({
      next: (users) => {
        this.users = users;
        this.loading = false;
        this.cdr.markForCheck();
      },
      error: () => {
        this.errorMessage = 'Unable to load user accounts.';
        this.loading = false;
        this.cdr.markForCheck();
      },
    });
  }

  isSelf(user: AuthUser): boolean {
    return this.auth.currentUser?.id === user.id;
  }

  canEdit(user: AuthUser): boolean {
    return user.role !== 'super_admin' || this.isSelf(user);
  }

  formatRole(role: string): string {
    return role.replace('_', ' ');
  }

  openCreate(): void {
    this.editingUser = null;
    this.formError = '';
    this.feedbackMessage = '';
    this.userForm.controls.password.setValidators([
      Validators.required,
      Validators.minLength(12),
    ]);
    this.userForm.controls.role.enable();
    this.userForm.reset({
      email: '',
      role: 'teacher',
      password: '',
      is_active: true,
    });
    this.showForm = true;
  }

  openEdit(user: AuthUser): void {
    this.editingUser = user;
    this.formError = '';
    this.feedbackMessage = '';
    this.userForm.controls.password.setValidators([Validators.minLength(12)]);
    this.userForm.reset({
      email: user.email,
      role: user.role,
      password: '',
      is_active: user.is_active,
    });
    if (this.isSelf(user)) {
      this.userForm.controls.role.disable();
    } else {
      this.userForm.controls.role.enable();
    }
    this.showForm = true;
  }

  closeForm(): void {
    this.showForm = false;
    this.editingUser = null;
    this.formError = '';
  }

  submitForm(): void {
    this.userForm.markAllAsTouched();
    if (this.userForm.invalid) {
      return;
    }

    this.saving = true;
    this.formError = '';
    const raw = this.userForm.getRawValue();

    if (this.editingUser) {
      const payload: {
        email?: string;
        role?: UserRole;
        is_active?: boolean;
        password?: string | null;
      } = {
        email: raw.email.trim().toLowerCase(),
      };
      if (!this.isSelf(this.editingUser)) {
        payload.role = raw.role;
        payload.is_active = raw.is_active;
      }
      if (raw.password.trim()) {
        payload.password = raw.password;
      }

      this.auth.updateUser(this.editingUser.id, payload).subscribe({
        next: (updated) => {
          this.users = this.users.map((u) => (u.id === updated.id ? updated : u));
          this.feedbackMessage = `Updated ${updated.email}.`;
          this.saving = false;
          this.closeForm();
          this.cdr.markForCheck();
        },
        error: (err) => {
          this.formError = err?.error?.detail ?? 'Unable to update user account.';
          this.saving = false;
          this.cdr.markForCheck();
        },
      });
      return;
    }

    this.auth
      .createUser({
        email: raw.email.trim().toLowerCase(),
        password: raw.password,
        role: raw.role,
      })
      .subscribe({
        next: (created) => {
          this.users = [...this.users, created].sort((a, b) =>
            a.email.localeCompare(b.email),
          );
          this.feedbackMessage = `Created ${created.email}.`;
          this.saving = false;
          this.closeForm();
          this.cdr.markForCheck();
        },
        error: (err) => {
          this.formError = err?.error?.detail ?? 'Unable to create user account.';
          this.saving = false;
          this.cdr.markForCheck();
        },
      });
  }

  toggleActive(user: AuthUser): void {
    this.busyId = user.id;
    this.errorMessage = '';
    this.feedbackMessage = '';
    this.auth.setUserActive(user.id, !user.is_active).subscribe({
      next: (updated) => {
        this.users = this.users.map((u) => (u.id === updated.id ? updated : u));
        this.feedbackMessage = `${updated.email} is now ${updated.is_active ? 'active' : 'inactive'}.`;
        this.busyId = null;
        this.cdr.markForCheck();
      },
      error: (err) => {
        this.errorMessage = err?.error?.detail ?? 'Unable to update account status.';
        this.busyId = null;
        this.cdr.markForCheck();
      },
    });
  }

  confirmDelete(user: AuthUser): void {
    this.busyId = user.id;
    this.errorMessage = '';
    this.feedbackMessage = '';
    this.auth.deleteUser(user.id).subscribe({
      next: () => {
        this.users = this.users.filter((u) => u.id !== user.id);
        this.feedbackMessage = `Deleted ${user.email}.`;
        this.confirmDeleteId = null;
        this.busyId = null;
        this.cdr.markForCheck();
      },
      error: (err) => {
        this.errorMessage = err?.error?.detail ?? 'Unable to delete account.';
        this.confirmDeleteId = null;
        this.busyId = null;
        this.cdr.markForCheck();
      },
    });
  }
}
