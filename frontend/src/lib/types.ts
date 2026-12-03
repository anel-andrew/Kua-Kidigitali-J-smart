import type { components } from "../../../docs/api-types";

type S = components["schemas"];

export type User = S["User"];
export type UserRole = S["UserRole"];
export type AuthResponse = S["AuthResponse"];
export type Version = S["Version"];
export type VersionSummary = S["VersionSummary"];
export type Unit = S["Unit"];
export type Resource = S["Resource"];
export type ResourceType = S["ResourceType"];
export type Tool = S["Tool"];
export type Assessment = S["Assessment"];
export type AssessmentType = S["AssessmentType"];
export type LearnerAssessment = S["LearnerAssessment"];
export type LearnerQuestion = S["LearnerQuestion"];
export type Question = S["Question"];
export type QuestionInput = S["QuestionInput"];
export type Submission = S["Submission"];
export type SubmissionStatus = S["SubmissionStatus"];
export type SubmissionDetail = S["SubmissionDetail"];
export type Enrollment = S["Enrollment"];
export type Payment = S["Payment"];
export type Notification = S["Notification"];
export type FileRecord = S["File"];
export type FileAccess = S["FileAccess"];
export type FilePurpose = S["FilePurpose"];
export type Chat = S["Chat"];
export type GradeEntry = S["GradeEntry"];
export type MyAssessment = S["MyAssessment"];
export type Overview = S["Overview"];
export type Revenue = S["Revenue"];
export type VersionAnalytics = S["VersionAnalytics"];
export type KnowledgeStatusResponse = S["KnowledgeStatusResponse"];
export type ExerciseCompletion = S["ExerciseCompletion"];
export type CreateCourseRequest = S["CreateCourseRequest"];
export type UpdateVersionRequest = S["UpdateVersionRequest"];
export type CreateResourceRequest = S["CreateResourceRequest"];
export type CreateAssessmentRequest = S["CreateAssessmentRequest"];
export type ReviewRequest = S["ReviewRequest"];

export type RosterEntry = S["RosterEntry"];
export type LearnerDetail = S["LearnerDetail"];

export type Paged<T> = { items: T[]; total: number; page: number; page_size: number };
