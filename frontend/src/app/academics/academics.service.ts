import { HttpClient, HttpErrorResponse, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import {
  ApiErrorBody,
  Batch,
  BatchCapacityInfo,
  BatchCreatePayload,
  BatchStatus,
  BatchStudent,
  CourseManage,
  CourseMode,
  CoursePayload,
  CourseStatus,
  DuplicateCheckResult,
  EmploymentStatus,
  EnrolmentCreatePayload,
  EnrolmentStatus,
  EnrolmentUpdatePayload,
  PaginatedResponse,
  StaffPayload,
  StaffProfile,
  StudentCreatePayload,
  StudentDetail,
  StudentProfile,
  StudentSelfContactPayload,
  StudentStatus,
  TeacherDetail,
  TeacherPayload,
  TeacherProfile,
} from './academics.types';

export function extractApiError(err: unknown, fallback: string): string {
  if (err instanceof HttpErrorResponse) {
    const body = err.error as ApiErrorBody | null;
    if (body?.error?.message && body.error.message !== 'The request could not be completed.') {
      return body.error.message;
    }
    const details = body?.error?.details;
    if (details && typeof details === 'object' && 'message' in details) {
      return String((details as { message: unknown }).message);
    }
    if (Array.isArray(details) && details.length > 0) {
      const first = details[0] as { message?: string };
      if (first.message) {
        return first.message;
      }
    }
  }
  return fallback;
}

@Injectable({ providedIn: 'root' })
export class AcademicsService {
  private readonly http = inject(HttpClient);
  private readonly api = '/api/v1';

  // ---- Courses ----

  listCourses(filters: {
    search?: string;
    category?: string;
    mode?: CourseMode | '';
    status?: CourseStatus | '';
    is_published?: boolean | null;
    page?: number;
    page_size?: number;
  }): Observable<PaginatedResponse<CourseManage>> {
    let params = new HttpParams()
      .set('page', filters.page ?? 1)
      .set('page_size', filters.page_size ?? 10);
    if (filters.search?.trim()) params = params.set('search', filters.search.trim());
    if (filters.category?.trim()) params = params.set('category', filters.category.trim());
    if (filters.mode) params = params.set('mode', filters.mode);
    if (filters.status) params = params.set('status', filters.status);
    if (filters.is_published !== null && filters.is_published !== undefined) {
      params = params.set('is_published', filters.is_published);
    }
    return this.http.get<PaginatedResponse<CourseManage>>(`${this.api}/courses`, { params });
  }

  getCourse(id: string): Observable<CourseManage> {
    return this.http.get<CourseManage>(`${this.api}/courses/${id}`);
  }

  createCourse(payload: CoursePayload): Observable<CourseManage> {
    return this.http.post<CourseManage>(`${this.api}/courses`, payload);
  }

  updateCourse(id: string, payload: Partial<CoursePayload>): Observable<CourseManage> {
    return this.http.patch<CourseManage>(`${this.api}/courses/${id}`, payload);
  }

  archiveCourse(id: string): Observable<CourseManage> {
    return this.http.post<CourseManage>(`${this.api}/courses/${id}/archive`, {});
  }

  restoreCourse(id: string): Observable<CourseManage> {
    return this.http.post<CourseManage>(`${this.api}/courses/${id}/restore`, {});
  }

  deleteCourse(id: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/courses/${id}`);
  }

  // ---- Students ----

  listStudents(filters: {
    search?: string;
    status?: StudentStatus | '';
    is_archived?: boolean | null;
    batch_id?: string;
    sort_by?: string;
    sort_dir?: 'asc' | 'desc';
    page?: number;
    page_size?: number;
  }): Observable<PaginatedResponse<StudentProfile>> {
    let params = new HttpParams()
      .set('page', filters.page ?? 1)
      .set('page_size', filters.page_size ?? 10);
    if (filters.search?.trim()) params = params.set('search', filters.search.trim());
    if (filters.status) params = params.set('status', filters.status);
    if (filters.is_archived !== null && filters.is_archived !== undefined) {
      params = params.set('is_archived', filters.is_archived);
    }
    if (filters.batch_id) params = params.set('batch_id', filters.batch_id);
    if (filters.sort_by) params = params.set('sort_by', filters.sort_by);
    if (filters.sort_dir) params = params.set('sort_dir', filters.sort_dir);
    return this.http.get<PaginatedResponse<StudentProfile>>(`${this.api}/students`, { params });
  }

  getStudent(id: string): Observable<StudentDetail> {
    return this.http.get<StudentDetail>(`${this.api}/students/${id}`);
  }

  getMyStudentProfile(): Observable<StudentDetail> {
    return this.http.get<StudentDetail>(`${this.api}/students/me`);
  }

  updateMyStudentContact(payload: StudentSelfContactPayload): Observable<StudentDetail> {
    return this.http.patch<StudentDetail>(`${this.api}/students/me`, payload);
  }

  checkDuplicateStudents(fullName: string, phone: string): Observable<DuplicateCheckResult> {
    const params = new HttpParams().set('full_name', fullName).set('phone', phone);
    return this.http.get<DuplicateCheckResult>(`${this.api}/students/check-duplicates`, { params });
  }

  createStudent(payload: StudentCreatePayload): Observable<StudentProfile> {
    return this.http.post<StudentProfile>(`${this.api}/students`, payload);
  }

  updateStudent(id: string, payload: Partial<StudentCreatePayload>): Observable<StudentProfile> {
    return this.http.patch<StudentProfile>(`${this.api}/students/${id}`, payload);
  }

  archiveStudent(id: string, reason?: string): Observable<StudentProfile> {
    return this.http.post<StudentProfile>(`${this.api}/students/${id}/archive`, {
      reason: reason || null,
    });
  }

  restoreStudent(id: string): Observable<StudentProfile> {
    return this.http.post<StudentProfile>(`${this.api}/students/${id}/restore`, {});
  }

  deleteStudent(id: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/students/${id}`);
  }

  // ---- Batches ----

  listBatches(filters: {
    search?: string;
    course_id?: string;
    teacher_id?: string;
    status?: BatchStatus | '';
    include_archived?: boolean;
    page?: number;
    page_size?: number;
  }): Observable<PaginatedResponse<Batch>> {
    let params = new HttpParams()
      .set('page', filters.page ?? 1)
      .set('page_size', filters.page_size ?? 10);
    if (filters.search?.trim()) params = params.set('search', filters.search.trim());
    if (filters.course_id) params = params.set('course_id', filters.course_id);
    if (filters.teacher_id) params = params.set('teacher_id', filters.teacher_id);
    if (filters.status) params = params.set('status', filters.status);
    if (filters.include_archived) params = params.set('include_archived', true);
    return this.http.get<PaginatedResponse<Batch>>(`${this.api}/batches`, { params });
  }

  getBatch(id: string): Observable<Batch> {
    return this.http.get<Batch>(`${this.api}/batches/${id}`);
  }

  getBatchCapacity(id: string): Observable<BatchCapacityInfo> {
    return this.http.get<BatchCapacityInfo>(`${this.api}/batches/${id}/capacity`);
  }

  createBatch(payload: BatchCreatePayload): Observable<Batch> {
    return this.http.post<Batch>(`${this.api}/batches`, payload);
  }

  updateBatch(
    id: string,
    payload: Partial<Omit<BatchCreatePayload, 'course_id'>>,
  ): Observable<Batch> {
    return this.http.patch<Batch>(`${this.api}/batches/${id}`, payload);
  }

  archiveBatch(id: string): Observable<Batch> {
    return this.http.post<Batch>(`${this.api}/batches/${id}/archive`, {});
  }

  restoreBatch(id: string): Observable<Batch> {
    return this.http.post<Batch>(`${this.api}/batches/${id}/restore`, {});
  }

  deleteBatch(id: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/batches/${id}`);
  }

  // ---- Enrolments ----

  listEnrolments(filters: {
    student_id?: string;
    batch_id?: string;
    status?: EnrolmentStatus | '';
    page?: number;
    page_size?: number;
  }): Observable<PaginatedResponse<BatchStudent>> {
    let params = new HttpParams()
      .set('page', filters.page ?? 1)
      .set('page_size', filters.page_size ?? 20);
    if (filters.student_id) params = params.set('student_id', filters.student_id);
    if (filters.batch_id) params = params.set('batch_id', filters.batch_id);
    if (filters.status) params = params.set('status', filters.status);
    return this.http.get<PaginatedResponse<BatchStudent>>(`${this.api}/enrolments`, { params });
  }

  enrolStudent(payload: EnrolmentCreatePayload): Observable<BatchStudent> {
    return this.http.post<BatchStudent>(`${this.api}/enrolments`, payload);
  }

  updateEnrolment(id: string, payload: EnrolmentUpdatePayload): Observable<BatchStudent> {
    return this.http.patch<BatchStudent>(`${this.api}/enrolments/${id}`, payload);
  }

  withdrawEnrolment(id: string): Observable<BatchStudent> {
    return this.http.post<BatchStudent>(`${this.api}/enrolments/${id}/withdraw`, {});
  }

  // ---- Teachers ----

  listTeachers(filters: {
    search?: string;
    employment_status?: EmploymentStatus | '';
    is_archived?: boolean | null;
    page?: number;
    page_size?: number;
  }): Observable<PaginatedResponse<TeacherProfile>> {
    let params = new HttpParams()
      .set('page', filters.page ?? 1)
      .set('page_size', filters.page_size ?? 10);
    if (filters.search?.trim()) params = params.set('search', filters.search.trim());
    if (filters.employment_status) {
      params = params.set('employment_status', filters.employment_status);
    }
    if (filters.is_archived !== null && filters.is_archived !== undefined) {
      params = params.set('is_archived', filters.is_archived);
    }
    return this.http.get<PaginatedResponse<TeacherProfile>>(`${this.api}/teachers`, { params });
  }

  getTeacher(id: string): Observable<TeacherDetail> {
    return this.http.get<TeacherDetail>(`${this.api}/teachers/${id}`);
  }

  getMyTeacherProfile(): Observable<TeacherDetail> {
    return this.http.get<TeacherDetail>(`${this.api}/teachers/me`);
  }

  createTeacher(payload: TeacherPayload): Observable<TeacherProfile> {
    return this.http.post<TeacherProfile>(`${this.api}/teachers`, payload);
  }

  updateTeacher(id: string, payload: Partial<TeacherPayload>): Observable<TeacherProfile> {
    return this.http.patch<TeacherProfile>(`${this.api}/teachers/${id}`, payload);
  }

  archiveTeacher(id: string): Observable<TeacherProfile> {
    return this.http.post<TeacherProfile>(`${this.api}/teachers/${id}/archive`, {});
  }

  restoreTeacher(id: string): Observable<TeacherProfile> {
    return this.http.post<TeacherProfile>(`${this.api}/teachers/${id}/restore`, {});
  }

  deleteTeacher(id: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/teachers/${id}`);
  }

  // ---- Staff ----

  listStaff(filters: {
    search?: string;
    department?: string;
    employment_status?: EmploymentStatus | '';
    is_archived?: boolean | null;
    page?: number;
    page_size?: number;
  }): Observable<PaginatedResponse<StaffProfile>> {
    let params = new HttpParams()
      .set('page', filters.page ?? 1)
      .set('page_size', filters.page_size ?? 10);
    if (filters.search?.trim()) params = params.set('search', filters.search.trim());
    if (filters.department?.trim()) params = params.set('department', filters.department.trim());
    if (filters.employment_status) {
      params = params.set('employment_status', filters.employment_status);
    }
    if (filters.is_archived !== null && filters.is_archived !== undefined) {
      params = params.set('is_archived', filters.is_archived);
    }
    return this.http.get<PaginatedResponse<StaffProfile>>(`${this.api}/staff`, { params });
  }

  createStaff(payload: StaffPayload): Observable<StaffProfile> {
    return this.http.post<StaffProfile>(`${this.api}/staff`, payload);
  }

  updateStaff(id: string, payload: Partial<StaffPayload>): Observable<StaffProfile> {
    return this.http.patch<StaffProfile>(`${this.api}/staff/${id}`, payload);
  }

  archiveStaff(id: string): Observable<StaffProfile> {
    return this.http.post<StaffProfile>(`${this.api}/staff/${id}/archive`, {});
  }

  restoreStaff(id: string): Observable<StaffProfile> {
    return this.http.post<StaffProfile>(`${this.api}/staff/${id}/restore`, {});
  }

  deleteStaff(id: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/staff/${id}`);
  }
}
