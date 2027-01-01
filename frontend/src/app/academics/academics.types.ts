import { AuthUser } from '../auth/auth.types';

export type StudentStatus = 'active' | 'completed' | 'discontinued' | 'suspended';
export type EmploymentStatus = 'active' | 'inactive' | 'resigned';
export type CourseMode = 'classroom' | 'online' | 'hybrid';
export type CourseStatus = 'active' | 'archived';
export type BatchStatus =
  | 'planned'
  | 'active'
  | 'completed'
  | 'discontinued'
  | 'suspended'
  | 'archived';
export type EnrolmentStatus = 'active' | 'completed' | 'withdrawn' | 'suspended';

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ApiErrorBody {
  error?: {
    code?: string;
    message?: string;
    details?: unknown;
  };
}

export interface CourseSummary {
  id: string;
  code: string;
  slug: string;
  title: string;
  category: string;
  mode: CourseMode;
  fee_amount: string | null;
  currency: string;
  status: CourseStatus;
  is_published: boolean;
}

export interface TeacherSummary {
  id: string;
  full_name: string;
  designation: string | null;
}

export interface StudentSummary {
  id: string;
  admission_number: string;
  full_name: string;
  phone: string;
  status: StudentStatus;
  is_archived: boolean;
}

export interface BatchSummary {
  id: string;
  code: string;
  name: string;
  course_id: string;
  start_date: string;
  end_date: string;
  schedule: string;
  capacity: number;
  classroom: string | null;
  status: BatchStatus;
  course: CourseSummary | null;
  teacher: TeacherSummary | null;
}

export interface CourseModuleInput {
  title: string;
  description: string | null;
  sort_order: number;
}

export interface CourseModuleRead extends CourseModuleInput {
  id: string;
  course_id: string;
}

export interface CourseManage {
  id: string;
  code: string;
  slug: string;
  title: string;
  category: string;
  short_description: string;
  description: string;
  duration: string;
  eligibility: string;
  learning_outcomes: string[];
  mode: CourseMode;
  fee_amount: string | null;
  currency: string;
  internship_available: boolean;
  is_published: boolean;
  status: CourseStatus;
  modules: CourseModuleRead[];
  batch_count: number;
  active_enrolment_count: number;
  created_at: string;
  updated_at: string;
}

export interface CoursePayload {
  code?: string | null;
  slug?: string | null;
  title: string;
  category: string;
  short_description: string;
  description: string;
  duration: string;
  eligibility: string;
  learning_outcomes: string[];
  mode: CourseMode;
  fee_amount: string | null;
  currency: string;
  internship_available: boolean;
  is_published: boolean;
  modules: CourseModuleInput[];
}

export interface StudentProfile {
  id: string;
  user_id: string | null;
  admission_number: string;
  full_name: string;
  guardian_name: string | null;
  date_of_birth: string | null;
  phone: string;
  alternate_phone: string | null;
  email: string | null;
  address: string | null;
  photo: string | null;
  emergency_contact_name: string | null;
  emergency_contact_phone: string | null;
  joining_date: string;
  status: StudentStatus;
  notes: string | null;
  is_archived: boolean;
  archived_at: string | null;
  archived_reason: string | null;
  active_enrolment_count: number;
  created_at: string;
  updated_at: string;
  user: AuthUser | null;
}

export interface StudentDetail extends StudentProfile {
  enrolments: BatchStudent[];
}

export interface StudentCreatePayload {
  admission_number?: string | null;
  full_name: string;
  guardian_name?: string | null;
  date_of_birth?: string | null;
  phone: string;
  alternate_phone?: string | null;
  email?: string | null;
  address?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  joining_date: string;
  status: StudentStatus;
  notes?: string | null;
  allow_duplicate?: boolean;
  override_reason?: string | null;
}

export interface StudentSelfContactPayload {
  phone?: string;
  alternate_phone?: string | null;
  email?: string | null;
  address?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
}

export interface DuplicateCheckResult {
  has_duplicates: boolean;
  matches: StudentSummary[];
}

export interface TeacherProfile {
  id: string;
  user_id: string | null;
  employee_code: string | null;
  full_name: string;
  phone: string;
  alternate_phone: string | null;
  email: string | null;
  designation: string | null;
  specialization: string | null;
  joining_date: string;
  employment_status: EmploymentStatus;
  address: string | null;
  notes: string | null;
  is_archived: boolean;
  archived_at: string | null;
  assigned_batch_count: number;
  created_at: string;
  updated_at: string;
  user: AuthUser | null;
}

export interface TeacherDetail extends TeacherProfile {
  batches: Batch[];
}

export interface TeacherPayload {
  employee_code?: string | null;
  full_name: string;
  phone: string;
  alternate_phone?: string | null;
  email?: string | null;
  designation?: string | null;
  specialization?: string | null;
  joining_date: string;
  employment_status: EmploymentStatus;
  address?: string | null;
  notes?: string | null;
}

export interface StaffProfile {
  id: string;
  user_id: string | null;
  employee_code: string | null;
  full_name: string;
  phone: string;
  email: string | null;
  designation: string | null;
  department: string | null;
  joining_date: string;
  employment_status: EmploymentStatus;
  address: string | null;
  notes: string | null;
  is_archived: boolean;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
  user: AuthUser | null;
}

export interface StaffPayload {
  employee_code?: string | null;
  full_name: string;
  phone: string;
  email?: string | null;
  designation?: string | null;
  department?: string | null;
  joining_date: string;
  employment_status: EmploymentStatus;
  address?: string | null;
  notes?: string | null;
}

export interface Batch {
  id: string;
  code: string;
  name: string;
  course_id: string;
  teacher_id: string | null;
  start_date: string;
  end_date: string;
  schedule: string;
  capacity: number;
  classroom: string | null;
  status: BatchStatus;
  enrolled_count: number;
  available_slots: number;
  created_at: string;
  updated_at: string;
  course: CourseSummary | null;
  teacher: TeacherSummary | null;
}

export interface BatchCreatePayload {
  code?: string | null;
  name: string;
  course_id: string;
  teacher_id?: string | null;
  start_date: string;
  end_date: string;
  schedule: string;
  capacity: number;
  classroom?: string | null;
  status: BatchStatus;
}

export interface BatchCapacityInfo {
  batch_id: string;
  batch_code: string;
  capacity: number;
  current_enrolled: number;
  available_slots: number;
  at_capacity: boolean;
}

export interface BatchStudent {
  id: string;
  batch_id: string;
  student_id: string;
  enrolment_date: string;
  status: EnrolmentStatus;
  agreed_fee: string;
  discount_amount: string;
  net_fee: string;
  capacity_override: boolean;
  capacity_override_reason: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
  batch: BatchSummary | null;
  student: StudentSummary | null;
}

export interface EnrolmentCreatePayload {
  student_id: string;
  batch_id: string;
  enrolment_date?: string | null;
  status?: EnrolmentStatus;
  agreed_fee?: string;
  discount_amount?: string;
  capacity_override?: boolean;
  capacity_override_reason?: string | null;
  notes?: string | null;
}

export interface EnrolmentUpdatePayload {
  agreed_fee?: string;
  discount_amount?: string;
  status?: EnrolmentStatus;
  capacity_override?: boolean;
  capacity_override_reason?: string | null;
  notes?: string | null;
}
