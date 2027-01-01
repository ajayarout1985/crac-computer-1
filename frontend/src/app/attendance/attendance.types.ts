export type AttendanceStatus = 'present' | 'absent' | 'late' | 'excused';
export type AssessmentType = 'quiz' | 'assignment' | 'practical' | 'exam' | 'project' | 'other';
export type ResultStatus = 'graded' | 'absent' | 'excused';

export interface AttendanceRecordInput {
  student_id: string;
  status: AttendanceStatus;
  remarks?: string | null;
}

export interface AttendanceRecord {
  id: string;
  session_id: string;
  student_id: string;
  admission_number: string;
  student_name: string;
  status: AttendanceStatus;
  remarks: string | null;
}

export interface AttendanceSessionSummary {
  id: string;
  batch_id: string;
  batch_code: string;
  batch_name: string;
  course_title: string;
  session_date: string;
  topic: string | null;
  notes: string | null;
  total_records: number;
  present_count: number;
  absent_count: number;
  late_count: number;
  excused_count: number;
  created_at: string;
}

export interface AttendanceSessionDetail extends AttendanceSessionSummary {
  records: AttendanceRecord[];
}

export interface StudentAttendanceEntry {
  session_id: string;
  batch_code: string;
  batch_name: string;
  course_title: string;
  session_date: string;
  topic: string | null;
  status: AttendanceStatus;
  remarks: string | null;
}

export interface StudentAttendanceSummary {
  student_id: string;
  admission_number: string;
  full_name: string;
  total_sessions: number;
  present_count: number;
  absent_count: number;
  late_count: number;
  excused_count: number;
  attendance_percentage: string;
  entries: StudentAttendanceEntry[];
}

export interface Assessment {
  id: string;
  batch_id: string;
  batch_code: string;
  batch_name: string;
  course_title: string;
  title: string;
  assessment_type: AssessmentType;
  max_marks: string;
  pass_marks: string;
  assessment_date: string;
  description: string | null;
  is_released: boolean;
  result_count: number;
}

export interface AssessmentResult {
  id: string;
  assessment_id: string;
  student_id: string;
  admission_number: string;
  student_name: string;
  status: ResultStatus;
  marks_obtained: string | null;
  grade: string | null;
  remarks: string | null;
  passed: boolean | null;
}

export interface AssessmentDetail extends Assessment {
  results: AssessmentResult[];
}

export interface AssessmentResultInput {
  student_id: string;
  status: ResultStatus;
  marks_obtained?: string | null;
  grade?: string | null;
  remarks?: string | null;
}

export interface StudentAssessmentResultEntry {
  assessment_id: string;
  batch_code: string;
  course_title: string;
  title: string;
  assessment_type: AssessmentType;
  assessment_date: string;
  max_marks: string;
  pass_marks: string;
  status: ResultStatus;
  marks_obtained: string | null;
  grade: string | null;
  passed: boolean | null;
  remarks: string | null;
}
