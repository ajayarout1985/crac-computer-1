import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { PaginatedResponse } from '../academics/academics.types';
import {
  Assessment,
  AssessmentDetail,
  AssessmentResultInput,
  AssessmentType,
  AttendanceRecordInput,
  AttendanceSessionDetail,
  AttendanceSessionSummary,
  StudentAssessmentResultEntry,
  StudentAttendanceSummary,
} from './attendance.types';

@Injectable({ providedIn: 'root' })
export class AttendanceService {
  private readonly http = inject(HttpClient);
  private readonly api = '/api/v1';

  listSessions(filters: {
    batch_id?: string;
    date_from?: string;
    date_to?: string;
    page?: number;
    page_size?: number;
  }): Observable<PaginatedResponse<AttendanceSessionSummary>> {
    let params = new HttpParams()
      .set('page', filters.page ?? 1)
      .set('page_size', filters.page_size ?? 10);
    if (filters.batch_id) params = params.set('batch_id', filters.batch_id);
    if (filters.date_from) params = params.set('date_from', filters.date_from);
    if (filters.date_to) params = params.set('date_to', filters.date_to);
    return this.http.get<PaginatedResponse<AttendanceSessionSummary>>(
      `${this.api}/attendance/sessions`,
      { params },
    );
  }

  getSession(id: string): Observable<AttendanceSessionDetail> {
    return this.http.get<AttendanceSessionDetail>(`${this.api}/attendance/sessions/${id}`);
  }

  createSession(payload: {
    batch_id: string;
    session_date: string;
    topic?: string | null;
    notes?: string | null;
    records: AttendanceRecordInput[];
  }): Observable<AttendanceSessionDetail> {
    return this.http.post<AttendanceSessionDetail>(`${this.api}/attendance/sessions`, payload);
  }

  upsertRecords(
    sessionId: string,
    records: AttendanceRecordInput[],
  ): Observable<AttendanceSessionDetail> {
    return this.http.put<AttendanceSessionDetail>(
      `${this.api}/attendance/sessions/${sessionId}/records`,
      { records },
    );
  }

  getMyAttendance(): Observable<StudentAttendanceSummary> {
    return this.http.get<StudentAttendanceSummary>(`${this.api}/attendance/my`);
  }

  getStudentAttendance(studentId: string): Observable<StudentAttendanceSummary> {
    return this.http.get<StudentAttendanceSummary>(`${this.api}/attendance/students/${studentId}`);
  }

  // ---- Assessments ----

  listAssessments(filters: {
    batch_id?: string;
    page?: number;
    page_size?: number;
  }): Observable<PaginatedResponse<Assessment>> {
    let params = new HttpParams()
      .set('page', filters.page ?? 1)
      .set('page_size', filters.page_size ?? 10);
    if (filters.batch_id) params = params.set('batch_id', filters.batch_id);
    return this.http.get<PaginatedResponse<Assessment>>(`${this.api}/assessments`, { params });
  }

  getAssessment(id: string): Observable<AssessmentDetail> {
    return this.http.get<AssessmentDetail>(`${this.api}/assessments/${id}`);
  }

  createAssessment(payload: {
    batch_id: string;
    title: string;
    assessment_type: AssessmentType;
    max_marks: string;
    pass_marks: string;
    assessment_date: string;
    description?: string | null;
    is_released: boolean;
  }): Observable<AssessmentDetail> {
    return this.http.post<AssessmentDetail>(`${this.api}/assessments`, payload);
  }

  updateAssessment(
    id: string,
    payload: { is_released?: boolean; title?: string },
  ): Observable<AssessmentDetail> {
    return this.http.patch<AssessmentDetail>(`${this.api}/assessments/${id}`, payload);
  }

  upsertResults(
    assessmentId: string,
    results: AssessmentResultInput[],
  ): Observable<AssessmentDetail> {
    return this.http.put<AssessmentDetail>(`${this.api}/assessments/${assessmentId}/results`, {
      results,
    });
  }

  getMyResults(): Observable<StudentAssessmentResultEntry[]> {
    return this.http.get<StudentAssessmentResultEntry[]>(`${this.api}/assessments/my-results`);
  }

  getStudentResults(studentId: string): Observable<StudentAssessmentResultEntry[]> {
    return this.http.get<StudentAssessmentResultEntry[]>(
      `${this.api}/assessments/students/${studentId}/results`,
    );
  }
}
