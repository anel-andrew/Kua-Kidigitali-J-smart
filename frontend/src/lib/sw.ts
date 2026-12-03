// Interface text for values the API returns as codes and enums, plus formatters.
// Everything here follows the active language (see i18n.tsx). The file keeps its original name.
import { ApiError } from "./api";
import { getLang, localized, tr } from "./i18n";
import type { AssessmentType, ResourceType, SubmissionStatus, UserRole } from "./types";

const ERRORS = localized<string>({
  sw: {
    INVALID_CREDENTIALS: "Barua pepe au nenosiri si sahihi.",
    EMAIL_ALREADY_EXISTS: "Barua pepe hii tayari ina akaunti. Ingia badala yake.",
    ACCOUNT_INACTIVE: "Akaunti hii imesitishwa. Wasiliana na msimamizi.",
    UNAUTHENTICATED: "Ingia kwanza ili kuendelea.",
    FORBIDDEN: "Huna ruhusa ya kufanya hili.",
    NOT_FOUND: "Hatukupata ulichokitafuta.",
    CONFLICT: "Kuna mgongano na taarifa zilizopo. Pakia upya kisha ujaribu tena.",
    VALIDATION_ERROR: "Baadhi ya taarifa si sahihi. Zikague kisha ujaribu tena.",
    RATE_LIMITED: "Umejaribu mara nyingi mno. Subiri dakika moja kisha ujaribu tena.",
    UNIT_LOCKED: "Sehemu hii bado imefungwa. Maliza sehemu zilizotangulia kwanza.",
    PAYMENT_REQUIRED: "Kozi hii ni ya kulipia. Lipa ili kuifungua.",
    ALREADY_OWNED: "Tayari unamiliki kozi hii.",
    PUBLISH_VALIDATION_FAILED: "Kozi haijakamilika kuchapishwa.",
    FILE_TOO_LARGE: "Faili ni kubwa mno.",
    UNSUPPORTED_FILE_TYPE: "Aina hii ya faili haikubaliki.",
    STALE_REVISION: "Jaribio hili limehaririwa. Pakia upya ukurasa kisha ujibu tena.",
    ATTEMPTS_EXHAUSTED: "Umetumia majaribio yote yanayoruhusiwa.",
    DEADLINE_PASSED: "Muda wa kuwasilisha umepita.",
    ASSESSMENTS_INCOMPLETE: "Maliza kazi za lazima za sehemu hii kwanza.",
    PROVIDER_UNAVAILABLE: "Huduma hii haipatikani kwa sasa. Jaribu tena baadaye.",
    INVALID_OPERATION: "Kitendo hiki hakiwezekani kwa sasa.",
    INTERNAL_ERROR: "Hitilafu imetokea upande wetu. Jaribu tena.",
    NETWORK: "Hatuwezi kufikia seva. Kagua mtandao wako kisha ujaribu tena.",
    UNKNOWN: "Ombi halikukamilika. Jaribu tena.",
  },
  en: {
    INVALID_CREDENTIALS: "The email or password is incorrect.",
    EMAIL_ALREADY_EXISTS: "This email already has an account. Log in instead.",
    ACCOUNT_INACTIVE: "This account has been suspended. Contact the administrator.",
    UNAUTHENTICATED: "Log in to continue.",
    FORBIDDEN: "You don't have permission to do this.",
    NOT_FOUND: "We couldn't find what you were looking for.",
    CONFLICT: "This conflicts with existing data. Reload and try again.",
    VALIDATION_ERROR: "Some details are not valid. Check them and try again.",
    RATE_LIMITED: "Too many attempts. Wait a minute and try again.",
    UNIT_LOCKED: "This unit is still locked. Finish the earlier units first.",
    PAYMENT_REQUIRED: "This is a paid course. Pay to unlock it.",
    ALREADY_OWNED: "You already own this course.",
    PUBLISH_VALIDATION_FAILED: "The course is not ready to publish.",
    FILE_TOO_LARGE: "The file is too large.",
    UNSUPPORTED_FILE_TYPE: "This file type is not accepted.",
    STALE_REVISION: "This quiz has been edited. Reload the page and answer again.",
    ATTEMPTS_EXHAUSTED: "You have used all the allowed attempts.",
    DEADLINE_PASSED: "The submission deadline has passed.",
    ASSESSMENTS_INCOMPLETE: "Finish this unit's required work first.",
    PROVIDER_UNAVAILABLE: "This service is unavailable right now. Try again later.",
    INVALID_OPERATION: "This action isn't possible right now.",
    INTERNAL_ERROR: "Something went wrong on our side. Try again.",
    NETWORK: "We can't reach the server. Check your connection and try again.",
    UNKNOWN: "The request did not go through. Try again.",
  },
});

export function errorText(error: unknown): string {
  // || rather than ??: a proxy can answer with an empty message, which must not become a blank toast.
  if (error instanceof ApiError) return ERRORS[error.code] || error.message || ERRORS.UNKNOWN;
  return ERRORS.INTERNAL_ERROR;
}

/** The API writes field messages in English. The common ones are reworded in the active language. */
function fieldMessage(message: string): string {
  const atLeast = message.match(/at least (\d+) character/i);
  const atMost = message.match(/at most (\d+) character/i);
  const minimum = message.match(/greater than or equal to (\d+)/i);
  const maximum = message.match(/less than or equal to (\d+)/i);
  if (/valid email/i.test(message)) return tr("Barua pepe hii si sahihi. Ikague kisha ujaribu tena.", "This email address is not valid. Check it and try again.");
  if (/field required|must not be blank|should not be empty/i.test(message)) return tr("Jaza sehemu hii.", "Fill in this field.");
  if (atLeast) return tr(`Andika herufi ${atLeast[1]} au zaidi.`, `Use at least ${atLeast[1]} characters.`);
  if (atMost) return tr(`Usizidi herufi ${atMost[1]}.`, `Use no more than ${atMost[1]} characters.`);
  if (minimum) return tr(`Weka ${minimum[1]} au zaidi.`, `Enter ${minimum[1]} or more.`);
  if (maximum) return tr(`Weka ${maximum[1]} au pungufu.`, `Enter ${maximum[1]} or less.`);
  if (/https/i.test(message)) return tr("Kiungo kianze na https://.", "The link must start with https://.");
  return message;
}

export const fieldErrors = (error: unknown): Record<string, string> =>
  error instanceof ApiError
    ? Object.fromEntries(Object.entries(error.fieldErrors).map(([field, message]) => [field, fieldMessage(String(message))]))
    : {};

export const ROLE = localized<UserRole>({
  sw: { super_admin: "Msimamizi", tutor: "Mkufunzi", learner: "Mwanafunzi" },
  en: { super_admin: "Admin", tutor: "Tutor", learner: "Learner" },
});

export const RESOURCE = localized<ResourceType>({
  sw: {
    text: "Somo la maandishi",
    pdf: "PDF",
    video_upload: "Video",
    youtube: "Video ya YouTube",
    drive: "Faili la Google Drive",
  },
  en: {
    text: "Text lesson",
    pdf: "PDF",
    video_upload: "Video",
    youtube: "YouTube video",
    drive: "Google Drive file",
  },
});

export const ASSESSMENT = localized<AssessmentType>({
  sw: { mcq: "Jaribio la kuchagua", practical: "Kazi ya vitendo", exercise: "Zoezi" },
  en: { mcq: "Multiple-choice quiz", practical: "Practical work", exercise: "Exercise" },
});

export const SUBMISSION = localized<SubmissionStatus>({
  sw: {
    submitted: "Imewasilishwa",
    awaiting_review: "Inasubiri mapitio",
    graded: "Imepewa alama",
    stored_ungraded: "Imehifadhiwa",
    revision_requested: "Rekebisha uwasilishe tena",
  },
  en: {
    submitted: "Submitted",
    awaiting_review: "Awaiting review",
    graded: "Graded",
    stored_ungraded: "Saved",
    revision_requested: "Revise and resubmit",
  },
});

export const VERSION_STATUS = localized<"draft" | "published" | "archived">({
  sw: { draft: "Rasimu", published: "Imechapishwa", archived: "Imehifadhiwa kumbukumbu" },
  en: { draft: "Draft", published: "Published", archived: "Archived" },
});

export const PAYMENT_STATUS = localized<"pending" | "succeeded" | "failed" | "cancelled">({
  sw: { pending: "Inasubiri", succeeded: "Imefanikiwa", failed: "Imeshindikana", cancelled: "Imeghairiwa" },
  en: { pending: "Pending", succeeded: "Succeeded", failed: "Failed", cancelled: "Cancelled" },
});

export const tzs = (amount: number) => `TSh ${amount.toLocaleString("en-US")}`;

export const price = (v: { access_type: string; price_tzs: number }) =>
  v.access_type === "free" ? tr("Bure", "Free") : tzs(v.price_tzs);

export const percent = (n: number | null | undefined) =>
  n === null || n === undefined ? tr("Hakuna bado", "None yet") : `${Math.round(n * 10) / 10}%`;

const MONTHS = {
  sw: ["Jan", "Feb", "Mac", "Apr", "Mei", "Jun", "Jul", "Ago", "Sep", "Okt", "Nov", "Des"],
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
};

export function date(iso: string | null | undefined, withTime = false): string {
  if (!iso) return "";
  const d = new Date(iso);
  const day = `${d.getDate()} ${MONTHS[getLang()][d.getMonth()]} ${d.getFullYear()}`;
  if (!withTime) return day;
  return `${day}, ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

export function ago(iso: string): string {
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (mins < 1) return tr("sasa hivi", "just now");
  if (mins < 60) return tr(`dakika ${mins} zilizopita`, `${mins} min ago`);
  const hours = Math.round(mins / 60);
  if (hours < 24) return tr(`saa ${hours} zilizopita`, hours === 1 ? "1 hour ago" : `${hours} hours ago`);
  const days = Math.round(hours / 24);
  if (days < 30) return tr(`siku ${days} zilizopita`, days === 1 ? "1 day ago" : `${days} days ago`);
  return date(iso);
}

export const initials = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join("");

// Kanga sayings are Swahili by nature and stay untranslated on the cloth.
export const METHALI = [
  "Haba na haba hujaza kibaba",
  "Elimu ni bahari",
  "Penye nia pana njia",
  "Mwanzo wa mkeka ni chane mbili",
  "Bandu bandu huisha gogo",
  "Akili ni mali",
  "Subira huvuta heri",
  "Mchumia juani hulia kivulini",
  "Kidole kimoja hakivunji chawa",
  "Usipoziba ufa utajenga ukuta",
];
