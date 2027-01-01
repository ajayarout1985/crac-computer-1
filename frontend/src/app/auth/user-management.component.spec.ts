import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { vi } from 'vitest';
import { AuthService } from './auth.service';
import { AuthUser } from './auth.types';
import { UserManagementComponent } from './user-management.component';

describe('UserManagementComponent', () => {
  const selfUser: AuthUser = {
    id: 'u-self',
    email: 'owner@crac.edu',
    role: 'super_admin',
    is_active: true,
  };
  const teacherUser: AuthUser = {
    id: 'u-teacher',
    email: 'teacher@crac.edu',
    role: 'teacher',
    is_active: true,
  };

  let listUsers: ReturnType<typeof vi.fn>;
  let createUser: ReturnType<typeof vi.fn>;
  let updateUser: ReturnType<typeof vi.fn>;
  let setUserActive: ReturnType<typeof vi.fn>;
  let deleteUser: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    listUsers = vi.fn(() => of([selfUser, teacherUser]));
    createUser = vi.fn((payload) =>
      of({
        id: 'u-new',
        email: payload.email,
        role: payload.role,
        is_active: true,
      }),
    );
    updateUser = vi.fn((id, payload) =>
      of({
        ...teacherUser,
        id,
        email: payload.email ?? teacherUser.email,
        role: payload.role ?? teacherUser.role,
        is_active: payload.is_active ?? teacherUser.is_active,
      }),
    );
    setUserActive = vi.fn((id, isActive) =>
      of({ ...teacherUser, id, is_active: isActive }),
    );
    deleteUser = vi.fn(() => of(void 0));

    TestBed.configureTestingModule({
      imports: [UserManagementComponent],
      providers: [
        {
          provide: AuthService,
          useValue: {
            currentUser: selfUser,
            listUsers,
            createUser,
            updateUser,
            setUserActive,
            deleteUser,
          },
        },
      ],
    });
  });

  it('loads users and supports create, edit, deactivate, and delete', () => {
    const fixture = TestBed.createComponent(UserManagementComponent);
    fixture.detectChanges();
    const component = fixture.componentInstance;

    expect(component.users).toHaveLength(2);
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('teacher@crac.edu');

    // Create
    component.openCreate();
    component.userForm.setValue({
      email: 'new.staff@crac.edu',
      role: 'accountant',
      password: 'Valid-Passphrase-2035',
      is_active: true,
    });
    component.submitForm();
    expect(createUser).toHaveBeenCalledWith({
      email: 'new.staff@crac.edu',
      role: 'accountant',
      password: 'Valid-Passphrase-2035',
    });
    expect(component.users.some((u) => u.email === 'new.staff@crac.edu')).toBe(true);

    // Edit
    component.openEdit(teacherUser);
    component.userForm.patchValue({
      email: 'updated.teacher@crac.edu',
      role: 'admin',
      password: '',
      is_active: true,
    });
    component.submitForm();
    expect(updateUser).toHaveBeenCalledWith('u-teacher', {
      email: 'updated.teacher@crac.edu',
      role: 'admin',
      is_active: true,
    });

    // Toggle active
    component.toggleActive(teacherUser);
    expect(setUserActive).toHaveBeenCalledWith('u-teacher', false);

    // Delete
    component.confirmDelete(teacherUser);
    expect(deleteUser).toHaveBeenCalledWith('u-teacher');
    expect(component.users.some((u) => u.id === 'u-teacher')).toBe(false);
  });
});
